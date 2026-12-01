{
    "name": "Filemanager e-invoices",
    "summary": "Read XRechnung and CII invoices (XML) into voucher data, show them and make a PDF view.",
    "version": "19.0.1.0.0",
    "category": "Productivity",
    "author": "Waldemar Toews",
    "license": "LGPL-3",
    "depends": ["int_filemanager_beleg"],
    "external_dependencies": {"python": ["lxml", "reportlab"]},
    "data": [
        "security/ir.model.access.csv",
        "security/int_filemanager_einvoice_line_security.xml",
        "views/int_filemanager_document_views.xml",
    ],
}
