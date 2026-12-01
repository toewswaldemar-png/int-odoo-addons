{
    "name": "Service Workbench",
    "summary": "Monitor and control controllers of vehicles through the Service Workbench.",
    "description": (
        "Controllers are records that a service (the Go program that holds the line to the controller) reports to through the JSON-2 "
        "API of Odoo, with the API key of a service user. The service tells which family each controller belongs to and what it can "
        "do, and the lists show or hide what a controller cannot do. The module shows the process values and the errors, lets "
        "operators clamp and release values (every request is a record that the service carries out and that stays in the clamp "
        "log), and shows the accounts, the write log and the project library of the service."
    ),
    "version": "19.0.2.0.0",
    "category": "Productivity",
    "author": "Waldemar Toews",
    "license": "LGPL-3",
    "depends": ["base", "web", "bus", "mail"],
    "data": [
        "security/hm_workshop_groups.xml",
        "security/ir.model.access.csv",
        "data/hm_workshop_capability_data.xml",
        "views/hm_workshop_device_views.xml",
        "views/hm_workshop_parameter_views.xml",
        "views/hm_workshop_template_views.xml",
        "views/hm_workshop_command_views.xml",
        "views/hm_workshop_error_views.xml",
        "views/hm_workshop_error_memory_views.xml",
        "views/hm_workshop_can_views.xml",
        "views/hm_workshop_fs2_views.xml",
        "views/hm_workshop_log_views.xml",
        "views/hm_workshop_user_views.xml",
        "views/hm_workshop_project_views.xml",
        "views/hm_workshop_software_views.xml",
        "views/hm_workshop_project_version_views.xml",
        "wizard/hm_workshop_project_import_views.xml",
        "wizard/hm_workshop_control_views.xml",
        "views/hm_workshop_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hm_workshop/static/src/**/*",
        ],
    },
    "installable": True,
    "application": False,
}
