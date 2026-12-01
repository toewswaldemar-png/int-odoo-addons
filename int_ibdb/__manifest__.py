{
    "name": "Legacy ERP Archive (IBDB)",
    "summary": "Search and read the data of the old ERP (IBDB.FDB) that is kept as a read-only copy in PostgreSQL.",
    "description": (
        "The data of the old ERP lives in its own PostgreSQL database (ibdb) next to the one of Odoo, a table-for-table copy made by "
        "tools/ibdb/ibdb_mirror.py. This module reads it through foreign tables (postgres_fdw) and never writes to it: a search over "
        "the text of every table, the catalog of the tables with a view of any single row, and lists of the articles, the "
        "bills of materials, the addresses, the documents (quotations, orders, delivery notes, invoices) and the repairs with their positions."
    ),
    "version": "19.0.1.0.0",
    "category": "Productivity",
    "author": "Waldemar Toews",
    "license": "LGPL-3",
    "depends": ["base"],
    "data": [
        "security/int_ibdb_groups.xml",
        "security/ir.model.access.csv",
        "views/int_ibdb_search_views.xml",
        "views/int_ibdb_table_views.xml",
        "views/int_ibdb_article_views.xml",
        "views/int_ibdb_bom_views.xml",
        "views/int_ibdb_partner_views.xml",
        "views/int_ibdb_document_views.xml",
        "views/int_ibdb_repair_views.xml",
        "views/int_ibdb_menus.xml",
    ],
    "installable": True,
    "application": True,
    "pre_init_hook": "pre_init_hook",
}
