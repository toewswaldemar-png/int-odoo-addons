from odoo.exceptions import UserError

from . import models


def pre_init_hook(env):
    """Stop the installation with a clear message when the foreign tables of the copy are not there."""
    env.cr.execute("SELECT to_regclass('ibdb._tables') IS NOT NULL AND to_regclass('ibdb.search_index') IS NOT NULL")
    if not env.cr.fetchone()[0]:
        raise UserError(
            env._(
                "The foreign tables of the copy of the old ERP are missing. Run tools/ibdb/odoo_setup.sh for this database first "
                "(it connects the schema ibdb of this database to the database ibdb)."
            )
        )
