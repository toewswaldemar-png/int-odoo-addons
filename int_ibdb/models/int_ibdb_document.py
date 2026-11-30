from odoo import fields, models
from odoo.tools import SQL

# The names of the kinds of documents (BELEG.BELEGART) are not kept in the database: the old ERP has them in its program. These are
# read from the titles of the documents (BELEG.BELEGBEZ) of each kind; the other kinds are shown by their number.
DOCUMENT_KINDS = {
    72: "order_confirmation",
    74: "blanket_purchase",
    100: "quotation",
    101: "order",
    102: "delivery_note",
    103: "invoice",
    104: "reminder",
    105: "purchase_order",
    118: "inquiry",
    154: "repair_quotation",
    167: "blanket_repair",
    999: "order_confirmation",
    107: "stock",
    153: "8d_supplier",
    156: "8d_internal",
    165: "8d_customer",
    168: "goods_issue",
    173: "repair_purchase",
    174: "bailment",
}
KIND_SELECTION = [
    ("order_confirmation", "Order confirmation"),
    ("blanket_purchase", "Blanket purchase order"),
    ("quotation", "Quotation"),
    ("order", "Order"),
    ("delivery_note", "Delivery note"),
    ("invoice", "Invoice"),
    ("reminder", "Payment reminder"),
    ("purchase_order", "Purchase order"),
    ("inquiry", "Inquiry"),
    ("repair_quotation", "Repair quotation"),
    ("blanket_repair", "Blanket repair order"),
    ("stock", "Stock"),
    ("8d_supplier", "8D report (supplier)"),
    ("8d_internal", "8D report (internal)"),
    ("8d_customer", "8D report (customer)"),
    ("goods_issue", "Goods issue"),
    ("repair_purchase", "Repair purchase order"),
    ("bailment", "Free issue material"),
]


# The repair of a number, once: a join on a column that is not unique would show a row twice and give two rows the same id.
REPAIR_BY_NUMBER = "(SELECT DISTINCT ON (btrim(belegnummer)) btrim(belegnummer) AS number, soid FROM ibdb.repkopf ORDER BY btrim(belegnummer), soid)"


class IntIbdbPartner(models.Model):
    _name = "int.ibdb.partner"
    _description = "Address of the legacy ERP"
    _auto = False
    _order = "id desc"
    _rec_name = "name1"

    number = fields.Integer(string="Number", readonly=True)
    name1 = fields.Char(string="Name", readonly=True)
    name2 = fields.Char(string="Name 2", readonly=True)
    name3 = fields.Char(string="Name 3", readonly=True)
    short_name = fields.Char(readonly=True)
    street = fields.Char(readonly=True)
    zip = fields.Char(readonly=True)
    city = fields.Char(readonly=True)
    country = fields.Char(readonly=True)
    phone = fields.Char(readonly=True)
    phone2 = fields.Char(string="Phone 2", readonly=True)
    fax = fields.Char(readonly=True)
    mobile = fields.Char(readonly=True)
    email = fields.Char(readonly=True)
    website = fields.Char(readonly=True)
    vat_id = fields.Char(string="VAT ID", readonly=True)
    customer_no = fields.Char(string="Customer number", readonly=True)
    supplier_no = fields.Char(string="Supplier number", readonly=True)
    created_on = fields.Date(readonly=True)
    note = fields.Text(readonly=True)
    document_ids = fields.One2many("int.ibdb.document", "partner_id", string="Documents", readonly=True)

    @property
    def _table_query(self):
        # The bank details of the address (bank, blz, kontonr, iban, swift) are left out: they are in the copy, not in this list.
        return SQL(
            "SELECT oid AS id, nummer AS number, btrim(name1) AS name1, btrim(name2) AS name2, btrim(name3) AS name3, btrim(kurzname) AS short_name,"
            " btrim(strasse) AS street, btrim(plz) AS zip, btrim(ort) AS city, btrim(land) AS country, btrim(fon1) AS phone, btrim(fon2) AS phone2,"
            " btrim(fax1) AS fax, btrim(mobil) AS mobile, btrim(email) AS email, btrim(hpage) AS website, bemerkung AS note, btrim(ustident) AS vat_id,"
            " btrim(debnr) AS customer_no, btrim(krednr) AS supplier_no, datum::date AS created_on FROM ibdb.adressen"
        )


class IntIbdbDocument(models.Model):
    _name = "int.ibdb.document"
    _description = "Document of the legacy ERP"
    _auto = False
    _order = "id desc"
    _rec_name = "display_name"

    number = fields.Integer(string="Number", readonly=True)
    kind = fields.Integer(string="Kind (number)", readonly=True, help="The number of the kind of document in the old ERP; its name is in the title of the document.")
    kind_name = fields.Selection(KIND_SELECTION, string="Kind", readonly=True)
    title = fields.Char(readonly=True)
    date = fields.Date(readonly=True)
    due_date = fields.Date(readonly=True)
    delivery_date = fields.Date(readonly=True)
    partner_id = fields.Many2one("int.ibdb.partner", string="Address", readonly=True)
    name1 = fields.Char(string="Name", readonly=True)
    city = fields.Char(readonly=True)
    net = fields.Float(digits=(16, 2), readonly=True)
    vat = fields.Float(string="VAT", digits=(16, 2), readonly=True)
    gross = fields.Float(digits=(16, 2), readonly=True)
    open_amount = fields.Float(string="Open", digits=(16, 2), readonly=True)
    order_no = fields.Char(string="Order number", readonly=True)
    employee = fields.Char(readonly=True)
    note = fields.Text(readonly=True)
    header_text = fields.Text(readonly=True)
    footer_text = fields.Text(readonly=True)
    line_ids = fields.One2many("int.ibdb.document.line", "document_id", string="Positions", readonly=True)

    @property
    def _table_query(self):
        kinds = SQL("CASE b.belegart %s ELSE NULL END", SQL(" ").join(SQL("WHEN %s THEN %s", kind, key) for kind, key in DOCUMENT_KINDS.items()))
        return SQL(
            "SELECT b.oid AS id, b.nummer AS number, b.belegart::integer AS kind, %s AS kind_name, btrim(b.belegbez) AS title,"
            " b.belegdatum::date AS date, b.faellig::date AS due_date, b.liefertermin::date AS delivery_date, a.oid AS partner_id,"
            " btrim(b.name1) AS name1, btrim(b.ort) AS city, b.netto AS net, b.mwst AS vat, b.brutto AS gross, b.offen AS open_amount,"
            " btrim(b.bestellnr) AS order_no, btrim(b.bearbeiter) AS employee, b.bemerkung AS note, b.kopftext AS header_text,"
            " b.fusstext AS footer_text FROM ibdb.beleg b LEFT JOIN ibdb.adressen a ON a.oid = b.adroid",
            kinds,
        )

    def _compute_display_name(self):
        for document in self:
            kind = dict(self._fields["kind_name"]._description_selection(self.env)).get(document.kind_name) or str(document.kind or "")
            document.display_name = " ".join(filter(None, [kind, str(document.number or ""), document.name1]))


class IntIbdbDocumentLine(models.Model):
    _name = "int.ibdb.document.line"
    _description = "Position of a document of the legacy ERP"
    _auto = False
    _order = "id"
    _rec_name = "name"

    document_id = fields.Many2one("int.ibdb.document", string="Document", readonly=True)
    article_id = fields.Many2one("int.ibdb.article", string="Article", readonly=True)
    position = fields.Integer(readonly=True)
    article_no = fields.Char(string="Article number", readonly=True)
    name = fields.Char(string="Description", readonly=True)
    long_text = fields.Text(string="Text", readonly=True)
    quantity = fields.Float(digits=(16, 3), readonly=True)
    unit = fields.Char(readonly=True)
    price = fields.Float(string="Unit price", digits=(16, 4), readonly=True)
    discount = fields.Float(digits=(16, 2), readonly=True)
    total = fields.Float(digits=(16, 2), readonly=True)
    order_no = fields.Char(string="Order number", readonly=True)
    delivery_date = fields.Date(readonly=True)
    ident1 = fields.Char(string="Identification 1", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            "SELECT p.oid AS id, b.oid AS document_id, a.oid AS article_id, p.posnr AS position, btrim(p.artnr) AS article_no, btrim(p.text) AS name,"
            " p.postext AS long_text, p.stck AS quantity, btrim(p.einheit) AS unit, p.epreis AS price, p.rabatt AS discount, p.gpreis AS total,"
            " btrim(p.bestellnr) AS order_no, p.liefertermin::date AS delivery_date, btrim(p.identnr1) AS ident1"
            " FROM ibdb.belegpos p LEFT JOIN ibdb.beleg b ON b.oid = p.soid LEFT JOIN ibdb.artikel a ON a.oid = p.artoid"
        )


class IntIbdbRepair(models.Model):
    _name = "int.ibdb.repair"
    _description = "Repair of the legacy ERP"
    _auto = False
    _order = "id desc"
    _rec_name = "number"

    document_id = fields.Many2one("int.ibdb.document", string="Document", readonly=True)
    number = fields.Char(string="Number", readonly=True)
    kind = fields.Char(readonly=True)
    date = fields.Date(readonly=True)
    order_no = fields.Char(string="Order", readonly=True)
    customer_no = fields.Char(string="Customer number", readonly=True)
    name1 = fields.Char(string="Customer", readonly=True)
    city = fields.Char(readonly=True)
    technician = fields.Char(readonly=True)
    keyword = fields.Char(readonly=True)
    error = fields.Text(string="Fault", readonly=True)
    description = fields.Text(string="Repair", readonly=True)
    diagnosis = fields.Text(readonly=True)
    remark = fields.Text(readonly=True)
    received_on = fields.Date(readonly=True)
    removed_on = fields.Date(readonly=True)
    net = fields.Float(digits=(16, 2), readonly=True)
    gross = fields.Float(digits=(16, 2), readonly=True)
    customer_order = fields.Char(string="Customer order number", readonly=True)
    article_no = fields.Char(string="Article number", readonly=True)
    order_ids = fields.One2many("int.ibdb.repair.order", "repair_id", string="Devices", readonly=True)
    line_ids = fields.One2many("int.ibdb.repair.line", "repair_id", string="Positions", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            "SELECT DISTINCT ON (k.soid) k.soid AS id, b.oid AS document_id, btrim(k.belegnummer) AS number, btrim(k.belegart) AS kind,"
            " COALESCE(k.belegdatum, b.belegdatum)::date AS date, btrim(k.auftrag) AS order_no, btrim(k.kundenummer) AS customer_no,"
            " btrim(k.name1) AS name1, btrim(k.ort) AS city, btrim(k.techniker) AS technician, btrim(k.schlagwort) AS keyword, k.fehler AS error,"
            " k.repbeschreib AS description, k.befundung AS diagnosis, k.bemerk AS remark, k.weingangdatum::date AS received_on,"
            " k.ausbaudatm::date AS removed_on, k.netto AS net, k.brutto AS gross, btrim(k.rbestellnr) AS customer_order,"
            " btrim(k.rartikelnr) AS article_no FROM ibdb.repkopf k LEFT JOIN ibdb.beleg b ON b.oid = k.soid WHERE k.soid IS NOT NULL ORDER BY k.soid"
        )


class IntIbdbRepairLine(models.Model):
    _name = "int.ibdb.repair.line"
    _description = "Position of a repair of the legacy ERP"
    _auto = False
    _order = "id"
    _rec_name = "name"

    repair_id = fields.Many2one("int.ibdb.repair", string="Repair", readonly=True)
    article_id = fields.Many2one("int.ibdb.article", string="Article", readonly=True)
    article_no = fields.Char(string="Article number", readonly=True)
    name = fields.Char(string="Description", readonly=True)
    long_text = fields.Text(string="Text", readonly=True)
    quantity = fields.Float(digits=(16, 3), readonly=True)
    unit = fields.Char(readonly=True)
    price = fields.Float(string="Unit price", digits=(16, 4), readonly=True)
    discount = fields.Float(digits=(16, 2), readonly=True)
    total = fields.Float(digits=(16, 2), readonly=True)

    @property
    def _table_query(self):
        # The positions of the repairs are in two tables: the newer ones (REPKPOS) point to the document, the older ones (REPPOS) carry the
        # number of the repair. The old ones get an id above the new ones so that the ids stay apart.
        return SQL(
            "SELECT p._rowid AS id, k.soid AS repair_id, a.oid AS article_id, btrim(p.artnr) AS article_no, btrim(p.text) AS name,"
            " p.postext AS long_text, p.stck AS quantity, btrim(p.einheit) AS unit, p.epreis AS price, p.rabatt AS discount, p.gpreis AS total"
            " FROM ibdb.repkpos p LEFT JOIN (SELECT DISTINCT soid FROM ibdb.repkopf WHERE soid IS NOT NULL) k ON k.soid = p.belegsoid"
            " LEFT JOIN ibdb.artikel a ON a.oid = p.artoid"
            " UNION ALL"
            " SELECT 100000000 + p._rowid, k.soid, NULL, btrim(p.artnr), btrim(p.text), NULL, p.stck, btrim(p.einheit), p.epreis, p.rabatt, NULL"
            " FROM ibdb.reppos p LEFT JOIN " + REPAIR_BY_NUMBER + " k ON k.number = btrim(p.nummer)"
        )


class IntIbdbRepairOrder(models.Model):
    _name = "int.ibdb.repair.order"
    _description = "Device of a repair of the legacy ERP"
    _auto = False
    _order = "id desc"
    _rec_name = "device_name"

    repair_id = fields.Many2one("int.ibdb.repair", string="Repair", readonly=True)
    number = fields.Char(string="Number", readonly=True)
    date = fields.Date(readonly=True)
    customer = fields.Char(readonly=True)
    customer_no = fields.Char(string="Customer number", readonly=True)
    employee = fields.Char(readonly=True)
    status = fields.Char(readonly=True)
    device_no = fields.Char(string="Device number", readonly=True)
    device_name = fields.Char(string="Device", readonly=True)
    serial_no = fields.Char(string="Serial number", readonly=True, help="As the old ERP calls it; it mostly holds the key of the device type, for example TKL_BR185-1_.")
    part_name = fields.Char(string="Part", readonly=True)
    part_order_no = fields.Char(string="Part order number", readonly=True)
    article_no = fields.Char(string="Article number", readonly=True)
    keyword = fields.Char(readonly=True)
    ident = fields.Char(string="Identification", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            "SELECT a._rowid AS id, k.soid AS repair_id, btrim(a.belegnummer) AS number, a.datum::date AS date, btrim(a.name) AS customer,"
            " btrim(a.kundenummer) AS customer_no, btrim(a.mitarbeiter) AS employee, btrim(a.status) AS status, btrim(a.geraetid) AS device_no,"
            " btrim(a.abezeichnung) AS device_name, btrim(a.seriennr) AS serial_no, btrim(a.gbezeichnung) AS part_name, btrim(a.gbestellnr) AS part_order_no,"
            " btrim(a.rartikelnr) AS article_no, btrim(a.schlagwort) AS keyword, btrim(a.identnr) AS ident"
            " FROM ibdb.repauftrag a LEFT JOIN " + REPAIR_BY_NUMBER + " k ON k.number = btrim(a.belegnummer)"
        )
