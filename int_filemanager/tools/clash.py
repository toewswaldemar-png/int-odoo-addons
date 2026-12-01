"""The names that a move would make twice in one folder.

A folder cannot hold two active folders (or two active documents) of one name, case aside; the
unique indexes say so (``_name_per_parent``, ``_name_per_folder``). They fail with a message that
names nothing, so a move looks for the clash first, to tell which names it is.
"""

from collections import Counter

# The most names a message lists; the rest is counted.
CLASH_NAMES_SHOWN = 5
# How many names are tried for one new folder or file ("a", "a (2)", ...) before giving up.
NAME_TRIES = 1000


def clashing_names(records, column, target, names, moving):
    """Return the ``names`` that are taken in the folder ``target`` (none: the top level).

    ``records`` are the records that move, ``column`` is the field that holds their place and
    ``moving`` are the same records, as the ones that leave it. Two cases: a name that an active
    record of the target has already (the records that are moving are not counted, they leave their
    place), and a name that two of the moving records share, since they all come to the same place.
    Case does not matter, like in the index (``name_key``).
    """
    names = list(names)
    taken = []
    if names:
        # sudo: the moving records meet every active record of the target, also the ones that the
        # user may not read: the name is taken for everybody, as the unique index says
        found = records.sudo().search_fetch(
            [
                ("active", "=", True),
                (column, "=", target.id or False),
                ("id", "not in", moving.ids),
                ("name_key", "in", [name.lower() for name in names]),
            ],
            ["name_key"],
        )
        keys = set(found.mapped("name_key"))
        taken = [name for name in names if name.lower() in keys]
    twice = Counter(name.lower() for name in names)
    shared = [name for name in names if twice[name.lower()] > 1]
    return sorted({*taken, *shared}, key=str.lower)


def clash_summary(names):
    """Return the names for a message: the first few, then how many more there are."""
    shown = ", ".join(names[:CLASH_NAMES_SHOWN])
    more = len(names) - CLASH_NAMES_SHOWN
    return f"{shown} (+{more})" if more > 0 else shown
