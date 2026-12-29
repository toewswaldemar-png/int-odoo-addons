{
    "name": "Parish Calendar",
    "summary": "Edit the yearly parish calendar: monthly pages, events, birthdays and holidays.",
    "version": "19.0.1.2.0",
    "category": "Productivity",
    "author": "Waldemar Toews",
    "license": "LGPL-3",
    "depends": ["web"],
    "data": [
        "security/int_kalender_security.xml",
        "security/ir.model.access.csv",
        "data/int_kalender_entry_type_data.xml",
        "views/int_kalender_entry_type_views.xml",
        "views/int_kalender_entry_views.xml",
        "views/int_kalender_month_views.xml",
        "views/int_kalender_year_views.xml",
        "views/int_kalender_menus.xml",
    ],
    "assets": {
        "web.assets_backend": ["int_kalender/static/src/int_kalender_pdf_download.js"],
    },
    "external_dependencies": {"python": ["PIL"]},
    "application": True,
}
