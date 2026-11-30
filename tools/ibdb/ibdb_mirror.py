#!/usr/bin/env python3
"""Mirror the tables of the Firebird database IBDB.FDB into PostgreSQL, one to one, so that Odoo can search them.

The mirror is a copy for reading: every table of the original becomes a table with the same name (in lower case) and the same
columns in the schema "ibdb". Nothing of the original is changed, and the copy can be made again at any time (every load
empties a table first). Four steps, each its own command:

  plan     print what would be copied and where each table and column goes (no file is written)
  export   read the original and write one compressed file per table (PostgreSQL COPY text format) and a manifest
  load     create the tables in PostgreSQL and fill them from those files, then add the primary keys
  index    build the search index (ibdb.search_index) from the text columns of the tables
  verify   count the rows of every table in PostgreSQL and compare them with the original

What is kept apart (decided with the owner of the data):
  * Passwords and other credentials (BENUTZER.PW, BENUTZER.EXCHANGEPW, ZEITPERSO.APW, ...) are never copied.
  * Personal data of staff (the table PERSONAL, the working hours, and the private columns of BENUTZER: bank, religion, marital
    status, birth date, private phone and mail, pay supplements) go to the schema "ibdb_private". It is not in the search index and
    is not made visible to Odoo; only the owner of the database reads it.

The original is read through an embedded Firebird 2.5 (the file has on-disk structure 11.2, a newer Firebird cannot open it).
Work on a copy of the file, not on the file the ERP uses.

Usage:
  python ibdb_mirror.py plan   --fdb COPY.fdb --fb-dir fb-embed
  python ibdb_mirror.py export --fdb COPY.fdb --fb-dir fb-embed --out OUTDIR
  python ibdb_mirror.py load   --out OUTDIR --ssh unraid --container odoo_db
  python ibdb_mirror.py index  --ssh unraid --container odoo_db
  python ibdb_mirror.py verify --out OUTDIR --ssh unraid --container odoo_db
"""

import argparse
import datetime
import decimal
import gzip
import json
import os
import re
import subprocess
import sys
import time

# Firebird field types (RDB$FIELD_TYPE).
FB_SMALLINT, FB_INTEGER, FB_FLOAT, FB_DATE, FB_TIME, FB_CHAR, FB_BIGINT, FB_DOUBLE, FB_TIMESTAMP, FB_VARCHAR, FB_BLOB = 7, 8, 10, 12, 13, 14, 16, 27, 35, 37, 261

PUBLIC, PRIVATE = "ibdb", "ibdb_private"
# Columns that hold a credential: never copied, in any table.
CREDENTIAL_COLUMNS = {"PW", "EXCHANGEPW", "APW", "PWAENDERUNG", "PWAENDERUNG_AM"}
# Tables that hold personal data of staff: copied completely (without credentials) into the private schema.
PRIVATE_TABLES = {"PERSONAL", "PERSALLG", "ZEITPERSO", "ZEITPMONAT", "ZEITJAHR", "ZEITEN", "ZEITDIENSTSOLL", "MITARBEITERQUALICROSS"}
# Private columns of the user tables: they go to a table of the same name in the private schema, next to the primary key.
PRIVATE_COLUMNS_OF = {"BENUTZER", "BENUTZERDEL"}
PRIVATE_COLUMN = re.compile(
    r"^(MOBILPRIV|TELPRIV|EMAILPRIV|MAKONTO|MABLZ|MAKONFESSION|MAKINDER|MAFAMSTAND|MAGESCHLECHT|MASTAAT|MAGEBDAT|MASTEUER|MAPLZ|MABANK|"
    r"MASTRASSE|MAORT|MAGEBORT|MAIBAN|MABIC|URLAUB.*|.*ZULAGE|SDIENST.*|TIMEKORREKT|VOLLMACHT|EINTRITTDATUM|AUSTRITT.*)$"
)
# Tables that hold history or yearly snapshots: copied, but not put in the search index (they repeat the other tables).
NOT_INDEXED = re.compile(
    r"^(DATAHISTORY|DATASUBHISTORY|DATUMHISTORY|LAGERBUCHUNG_HIST|BELEGHISTORY|BELEGPOSHISTORY|DATAHISTORY_OLD|STUECKLISTENARTIKEL_OLD|"
    r"PROD0\d+|PRODARTIKEL0\d+|INVENTUR[01]\d+|INVENT0\d+|LAGER(PAH|PIR|PSZ)_\d+|ARTIKEL_N|FEHLERLOG|RECORDLOCK)$"
)
# Integer columns that are numbers people search for (article, order and document numbers): they go in the search text as well.
NUMBER_COLUMN = re.compile(r"(NUMMER|NR\d*|NR_.*|ARTNR|BESTELLNR|^PN$|^KUERZEL$)$")
# What names a row in the hit list, in this order.
NUMBER_TITLE = ("NUMMER", "ARTNR")
DESCRIPTION_TITLE = ("BEZEICHNUNG1", "NAME", "KURZNAME", "BEZEICHNUNG", "KURZBEZEICHNUNG", "TITEL", "TEXT", "BEMERKUNG")
SEARCH_TEXT_MAX = 4000


class Column:
    """One column of a table in the original."""

    def __init__(self, name, code, sub, scale, prec, nullable):
        self.name, self.code, self.sub, self.scale, self.prec, self.nullable = name, code, sub or 0, scale or 0, prec or 0, nullable

    @property
    def pg(self):
        """Return the PostgreSQL name of the column."""
        return self.name.lower()

    @property
    def is_text(self):
        return self.code in (FB_CHAR, FB_VARCHAR) or (self.code == FB_BLOB and self.sub == 1)

    @property
    def pg_type(self):
        """Return the PostgreSQL type that holds what this Firebird type holds."""
        if self.is_text:
            return "text"
        if self.code in (FB_SMALLINT, FB_INTEGER, FB_BIGINT):
            if self.scale < 0:
                return f"numeric({max(self.prec, -self.scale, 1)},{-self.scale})"
            return {FB_SMALLINT: "smallint", FB_INTEGER: "integer", FB_BIGINT: "bigint"}[self.code]
        types = {FB_FLOAT: "real", FB_DOUBLE: "double precision", FB_DATE: "date", FB_TIME: "time", FB_TIMESTAMP: "timestamp"}
        if self.code in types:
            return types[self.code]
        raise ValueError(f"column {self.name}: type {self.code}/{self.sub} is not known")


def connect(args):
    """Open the original through the embedded Firebird of --fb-dir (the folder with fbembed.dll, copied there as fbclient.dll)."""
    import fdb

    fb_dir = os.path.abspath(args.fb_dir)
    os.environ["PATH"] = fb_dir + os.pathsep + os.environ["PATH"]
    os.chdir(fb_dir)  # the runtime library of the embedded engine is found next to the dll
    fdb.load_api(os.path.join(fb_dir, "fbclient.dll"))
    return fdb.connect(dsn=os.path.abspath(args.fdb), user="SYSDBA", password="masterkey", charset=args.charset)


def read_catalog(con):
    """Return ({table: [Column]}, {table: [primary key column]}) of the original, without system tables and views."""
    cur = con.cursor()
    cur.execute(
        "SELECT TRIM(r.RDB$RELATION_NAME), TRIM(f.RDB$FIELD_NAME), d.RDB$FIELD_TYPE, d.RDB$FIELD_SUB_TYPE, d.RDB$FIELD_SCALE, d.RDB$FIELD_PRECISION,"
        " f.RDB$NULL_FLAG FROM RDB$RELATION_FIELDS f JOIN RDB$FIELDS d ON d.RDB$FIELD_NAME = f.RDB$FIELD_SOURCE"
        " JOIN RDB$RELATIONS r ON r.RDB$RELATION_NAME = f.RDB$RELATION_NAME WHERE r.RDB$SYSTEM_FLAG = 0 AND r.RDB$VIEW_BLR IS NULL"
        " ORDER BY 1, f.RDB$FIELD_POSITION"
    )
    tables = {}
    for table, name, code, sub, scale, prec, null_flag in cur.fetchall():
        tables.setdefault(table, []).append(Column(name, code, sub, scale, prec, not null_flag))
    cur.execute(
        "SELECT TRIM(c.RDB$RELATION_NAME), TRIM(s.RDB$FIELD_NAME) FROM RDB$RELATION_CONSTRAINTS c"
        " JOIN RDB$INDEX_SEGMENTS s ON s.RDB$INDEX_NAME = c.RDB$INDEX_NAME WHERE c.RDB$CONSTRAINT_TYPE = 'PRIMARY KEY'"
        " ORDER BY 1, s.RDB$FIELD_POSITION"
    )
    keys = {}
    for table, column in cur.fetchall():
        keys.setdefault(table, []).append(column)
    return tables, keys


def plan_targets(tables, keys):
    """Return the tables to make in PostgreSQL: [{schema, table, source, columns, key, rowid, dropped}].

    A target takes the columns of one table of the original. The user tables give two targets (public part and private part);
    the private tables give one; credentials are in none.
    """
    targets = []
    for source, columns in sorted(tables.items()):
        dropped = [c.name for c in columns if c.name in CREDENTIAL_COLUMNS]
        kept = [c for c in columns if c.name not in CREDENTIAL_COLUMNS]
        key = keys.get(source, [])
        if source in PRIVATE_TABLES:
            groups = [(PRIVATE, kept)]
        elif source in PRIVATE_COLUMNS_OF:
            private = [c for c in kept if PRIVATE_COLUMN.match(c.name) and c.name not in key]
            groups = [(PUBLIC, [c for c in kept if c not in private]), (PRIVATE, [c for c in kept if c.name in key] + private)]
        else:
            groups = [(PUBLIC, kept)]
        for schema, cols in groups:
            targets.append(
                {"schema": schema, "table": source.lower(), "source": source, "columns": cols, "key": key, "rowid": not key, "dropped": dropped}
            )
    return targets


def ddl(target):
    """Return the CREATE TABLE statement of a target."""
    lines = [f'  "{c.pg}" {c.pg_type}' for c in target["columns"]]
    if target["rowid"]:
        lines.append('  "_rowid" bigint GENERATED ALWAYS AS IDENTITY')
    return f'CREATE TABLE "{target["schema"]}"."{target["table"]}" (\n' + ",\n".join(lines) + "\n);"


def sql_text(value):
    """Return a text value the way COPY text format wants it (backslash, tab, line breaks escaped)."""
    return value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def copy_value(value):
    """Return one value as a field of a COPY line; None is \\N."""
    if value is None:
        return "\\N"
    if isinstance(value, str):
        return sql_text(value.replace("\x00", ""))
    if isinstance(value, bool):
        return "t" if value else "f"
    if isinstance(value, (int, decimal.Decimal)):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    raise TypeError(f"no rule for {type(value).__name__}")


def cmd_plan(args):
    con = connect(args)
    tables, keys = read_catalog(con)
    targets = plan_targets(tables, keys)
    private = [t for t in targets if t["schema"] == PRIVATE]
    print(f"{len(tables)} tables in the original, {len(targets)} tables to make ({len(private)} private).")
    for t in targets:
        if t["dropped"]:
            print(f"  credentials left out: {t['source']}.{', '.join(t['dropped'])}")
    for t in private:
        print(f"  private: {t['table']} ({len(t['columns'])} columns: {', '.join(c.name for c in t['columns'][:12])}{' ...' if len(t['columns']) > 12 else ''})")
    print(f"  without primary key (a row number is added): {sum(1 for t in targets if t['rowid'])}")


def cmd_export(args):
    con = connect(args)
    tables, keys = read_catalog(con)
    targets = plan_targets(tables, keys)
    os.makedirs(args.out, exist_ok=True)
    only = set(args.table or [])
    by_source = {}
    for t in targets:
        if not only or t["source"] in only:
            by_source.setdefault(t["source"], []).append(t)
    manifest = {"made": datetime.datetime.now().isoformat(timespec="seconds"), "fdb": os.path.basename(args.fdb), "tables": []}
    started = time.time()
    for number, (source, group) in enumerate(sorted(by_source.items()), 1):
        all_columns = []
        for t in group:
            for c in t["columns"]:
                if c not in all_columns:
                    all_columns.append(c)
        cur = con.cursor()
        cur.execute("SELECT " + ", ".join(f'"{c.name}"' for c in all_columns) + f' FROM "{source}"')
        index = {c.name: i for i, c in enumerate(all_columns)}
        files = {}
        counts = {id(t): 0 for t in group}
        for t in group:
            path = os.path.join(args.out, f"{t['schema']}.{t['table']}.copy.gz")
            files[id(t)] = gzip.open(path, "wt", encoding="utf-8", newline="\n", compresslevel=3)
        rows = 0
        while True:
            batch = cur.fetchmany(5000)
            if not batch:
                break
            for row in batch:
                rows += 1
                for t in group:
                    files[id(t)].write("\t".join(copy_value(row[index[c.name]]) for c in t["columns"]) + "\n")
        for t in group:
            files[id(t)].close()
        for t in group:
            manifest["tables"].append(
                {
                    "schema": t["schema"], "table": t["table"], "source": source, "rows": rows, "file": f"{t['schema']}.{t['table']}.copy.gz",
                    "key": [k.lower() for k in t["key"]], "rowid": t["rowid"], "ddl": ddl(t), "dropped": t["dropped"],
                    "columns": [{"name": c.pg, "type": c.pg_type, "text": c.is_text, "source_name": c.name} for c in t["columns"]],
                }
            )
        print(f"[{number}/{len(by_source)}] {source}: {rows} rows ({round(time.time() - started)} s)", flush=True)
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=1)
    print("manifest.json written")


def psql(args, sql_stream=None, sql=None):
    """Run psql in the container over ssh. sql goes as -c, sql_stream (bytes) is piped to stdin as a script."""
    cmd = ["ssh", args.ssh, f"docker exec -i {args.container} psql -U odoo -d {args.database} -v ON_ERROR_STOP=1 -q -t -A" + (" -f -" if sql_stream is not None else "")]
    if sql is not None:
        cmd = ["ssh", args.ssh, f"docker exec -i {args.container} psql -U odoo -d {args.database} -v ON_ERROR_STOP=1 -q -t -A"]
        sql_stream = sql.encode("utf-8")
    result = subprocess.run(cmd, input=sql_stream, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[:2000])
    return result.stdout.decode("utf-8", "replace")


def cmd_load(args):
    with open(os.path.join(args.out, "manifest.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    started = time.time()
    entries = [e for e in manifest["tables"] if not args.table or e["source"] in args.table]
    psql(args, sql="SET client_min_messages = warning; CREATE SCHEMA IF NOT EXISTS ibdb; CREATE SCHEMA IF NOT EXISTS ibdb_private;")
    for number, entry in enumerate(entries, 1):
        name = f'"{entry["schema"]}"."{entry["table"]}"'
        columns = ", ".join(f'"{c["name"]}"' for c in entry["columns"])
        with gzip.open(os.path.join(args.out, entry["file"]), "rb") as handle:
            data = handle.read()
        script = (f"BEGIN;\nDROP TABLE IF EXISTS {name};\n{entry['ddl']}\nCOPY {name} ({columns}) FROM STDIN;\n").encode("utf-8") + data + b"\\.\n"
        if entry["key"]:
            script += (f"ALTER TABLE {name} ADD PRIMARY KEY ({', '.join(chr(34) + k + chr(34) for k in entry['key'])});\n").encode("utf-8")
        script += (f"COMMENT ON TABLE {name} IS 'IBDB.FDB table {entry['source']}, {entry['rows']} rows, copied {manifest['made']}';\nCOMMIT;\n").encode("utf-8")
        psql(args, sql_stream=script)
        print(f"[{number}/{len(entries)}] {entry['schema']}.{entry['table']}: {entry['rows']} rows ({round(time.time() - started)} s)", flush=True)
    psql(args, sql="ANALYZE;")


def join_text(parts):
    """Return an SQL expression that joins the text of the parts with a space (concat_ws takes at most 100 arguments)."""
    chunks = [parts[i : i + 90] for i in range(0, len(parts), 90)]
    expressions = [f"concat_ws(' ', {', '.join(chunk)})" for chunk in chunks]
    return expressions[0] if len(expressions) == 1 else f"concat_ws(' ', {', '.join(expressions)})"


def cmd_index(args):
    with open(os.path.join(args.out, "manifest.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    statements = [
        "SET client_min_messages = warning; SET maintenance_work_mem = '256MB';",
        "DROP TABLE IF EXISTS ibdb.search_index;",
        "CREATE TABLE ibdb.search_index (id bigserial PRIMARY KEY, tbl text NOT NULL, pk text NOT NULL, title text, body_norm text NOT NULL);",
        "CREATE OR REPLACE FUNCTION ibdb.norm(text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT lower(public.unaccent('public.unaccent', $1)) $$;",
    ]
    indexed = []
    for entry in manifest["tables"]:
        if entry["schema"] != PUBLIC or NOT_INDEXED.match(entry["source"]):
            continue
        names = [c["source_name"] for c in entry["columns"]]
        parts = [f'"{c["name"]}"' for c in entry["columns"] if c["text"]]
        parts += [f'"{c["name"]}"::text' for c in entry["columns"] if not c["text"] and c["type"] in ("smallint", "integer", "bigint") and NUMBER_COLUMN.search(c["source_name"])]
        if not parts:
            continue
        number = next((f'"{n.lower()}"::text' for n in NUMBER_TITLE if n in names), None)
        description = next((f'"{n.lower()}"::text' for n in DESCRIPTION_TITLE if n in names), None)
        title = f"concat_ws(' ', {number or 'NULL'}, {description or 'NULL'})" if (number or description) else parts[0]
        key = "concat_ws('/', " + ", ".join(f'"{k}"' for k in entry["key"]) + ")" if entry["key"] else '"_rowid"::text'
        body = f"left(ibdb.norm({join_text(parts)}), {SEARCH_TEXT_MAX})"
        statements.append(
            f"INSERT INTO ibdb.search_index (tbl, pk, title, body_norm) SELECT '{entry['table']}', {key}, left({title}, 200), __body FROM"
            f' (SELECT *, {body} AS __body FROM "ibdb"."{entry["table"]}") x WHERE __body <> \'\';'
        )
        indexed.append(entry["table"])
    # The catalog of the tables for Odoo: what each table is called in the original, how many rows it has, what its key is.
    statements.append("DROP TABLE IF EXISTS ibdb._tables;")
    statements.append(
        "CREATE TABLE ibdb._tables (id serial PRIMARY KEY, tbl text NOT NULL UNIQUE, source text NOT NULL, row_count integer NOT NULL,"
        " key_columns text, columns text, indexed boolean NOT NULL);"
    )
    for entry in manifest["tables"]:
        if entry["schema"] != PUBLIC:
            continue
        quote = lambda text: "'" + text.replace("'", "''") + "'"  # noqa: E731
        statements.append(
            "INSERT INTO ibdb._tables (tbl, source, row_count, key_columns, columns, indexed) VALUES "
            f"({quote(entry['table'])}, {quote(entry['source'])}, {entry['rows']}, {quote(','.join(entry['key']))},"
            f" {quote(','.join(c['name'] for c in entry['columns']))}, {'true' if entry['table'] in indexed else 'false'});"
        )
    statements.append("CREATE INDEX search_index_trgm ON ibdb.search_index USING gin (body_norm gin_trgm_ops);")
    statements.append("CREATE INDEX search_index_tbl ON ibdb.search_index (tbl, pk);")
    statements.append("ANALYZE ibdb.search_index;")
    psql(args, sql_stream="\n".join(statements).encode("utf-8"))
    print(f"search index built from {len(indexed)} tables")


def cmd_verify(args):
    with open(os.path.join(args.out, "manifest.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    sql = " UNION ALL ".join(f"SELECT '{e['schema']}.{e['table']}', count(*) FROM \"{e['schema']}\".\"{e['table']}\"" for e in manifest["tables"])
    got = {}
    for line in psql(args, sql=sql).splitlines():
        name, count = line.rsplit("|", 1)
        got[name] = int(count)
    bad = 0
    for e in manifest["tables"]:
        name = f"{e['schema']}.{e['table']}"
        if got.get(name) != e["rows"]:
            bad += 1
            print(f"DIFFERENT {name}: original {e['rows']}, PostgreSQL {got.get(name)}")
    print(f"{len(manifest['tables'])} tables compared, {bad} different, {sum(got.values())} rows in PostgreSQL")
    sys.exit(1 if bad else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "export", "load", "index", "verify"])
    parser.add_argument("--fdb", help="the copy of IBDB.FDB")
    parser.add_argument("--fb-dir", help="folder of the embedded Firebird 2.5 (fbembed.dll copied as fbclient.dll)")
    parser.add_argument("--charset", default="WIN1252", help="character set the original was written in (its own is NONE)")
    parser.add_argument("--out", help="folder for the files")
    parser.add_argument("--ssh", default="unraid", help="ssh host of the PostgreSQL server")
    parser.add_argument("--container", default="odoo_db", help="docker container of PostgreSQL")
    parser.add_argument("--database", default="ibdb", help="database of the mirror")
    parser.add_argument("--table", action="append", help="only this table of the original (repeatable)")
    args = parser.parse_args()
    {"plan": cmd_plan, "export": cmd_export, "load": cmd_load, "index": cmd_index, "verify": cmd_verify}[args.command](args)


if __name__ == "__main__":
    main()
