"""MySQL / MariaDB schema introspection through information_schema.

Scoped to the connection's own database (MySQL's "schema"), read in a READ ONLY
transaction with the customer's credentials. Table privileges come from the user's
own SHOW GRANTS (global, database and table level), since MySQL has no
has_table_privilege(). All statements are static SQL with bound parameters.
"""

import re
from collections import defaultdict
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.queries.types import type_category
from app.schema_introspection.schemas import (
    ColumnInfo,
    ConstraintInfo,
    ForeignKeyInfo,
    IndexInfo,
    SchemaInfo,
    TableInfo,
    TablePrivileges,
)

MAX_TABLES = 2000
# Static SQL; the only input (:table) is a bound parameter.
_TABLES = text(
    "SELECT TABLE_SCHEMA AS `schema`, TABLE_NAME AS name, TABLE_TYPE AS kind, "
    "TABLE_ROWS AS estimated_rows FROM information_schema.TABLES "
    "WHERE TABLE_SCHEMA = DATABASE() AND (:table IS NULL OR TABLE_NAME = :table) "
    "ORDER BY TABLE_NAME LIMIT 2001"
)
_COLUMNS = text(
    "SELECT TABLE_NAME AS `table`, COLUMN_NAME AS name, COLUMN_TYPE AS data_type, "
    "IS_NULLABLE AS nullable, COLUMN_DEFAULT AS col_default, EXTRA AS extra, "
    "ORDINAL_POSITION AS position FROM information_schema.COLUMNS "
    "WHERE TABLE_SCHEMA = DATABASE() AND (:table IS NULL OR TABLE_NAME = :table) "
    "ORDER BY TABLE_NAME, ORDINAL_POSITION"
)
_KEYS = text(
    "SELECT k.TABLE_NAME AS `table`, k.CONSTRAINT_NAME AS name, c.CONSTRAINT_TYPE AS type, "
    "k.COLUMN_NAME AS col, k.REFERENCED_TABLE_SCHEMA AS ref_schema, "
    "k.REFERENCED_TABLE_NAME AS ref_table, k.REFERENCED_COLUMN_NAME AS ref_col "
    "FROM information_schema.KEY_COLUMN_USAGE k "
    "JOIN information_schema.TABLE_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA "
    "AND c.TABLE_NAME = k.TABLE_NAME AND c.CONSTRAINT_NAME = k.CONSTRAINT_NAME "
    "WHERE k.TABLE_SCHEMA = DATABASE() AND (:table IS NULL OR k.TABLE_NAME = :table) "
    "ORDER BY k.TABLE_NAME, k.CONSTRAINT_NAME, k.ORDINAL_POSITION"
)
_CHECKS = text(
    "SELECT TABLE_NAME AS `table`, CONSTRAINT_NAME AS name, CHECK_CLAUSE AS definition "
    "FROM information_schema.CHECK_CONSTRAINTS "
    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND (:table IS NULL OR TABLE_NAME = :table)"
)
_INDEXES = text(
    "SELECT TABLE_NAME AS `table`, INDEX_NAME AS name, NON_UNIQUE AS non_unique, "
    "COLUMN_NAME AS col FROM information_schema.STATISTICS "
    "WHERE TABLE_SCHEMA = DATABASE() AND (:table IS NULL OR TABLE_NAME = :table) "
    "ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX"
)
_KINDS = {"BASE TABLE": "table", "SYSTEM VERSIONED": "table", "VIEW": "view"}
_PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE")
_GRANT = re.compile(r"^GRANT (.+?) ON (\S+) TO ", re.IGNORECASE)


def _unquote(part: str) -> str:
    return part.strip().strip("`").replace("``", "`")


def grants_by_target(grants: list[str]) -> dict[tuple[str, str], set[str]]:
    """``{(db, table): {"SELECT", ...}}`` with ``"*"`` for any database or table."""
    result: dict[tuple[str, str], set[str]] = defaultdict(set)
    for line in grants:
        match = _GRANT.match(line.strip())
        if not match:
            continue
        privileges, target = match.groups()
        db, _, tbl = target.partition(".")
        key = (_unquote(db), _unquote(tbl) if tbl else "*")
        names = {p.strip().split("(")[0].strip().upper() for p in privileges.split(",")}
        if "ALL PRIVILEGES" in names or "ALL" in names:
            names = set(_PRIVS)
        result[key] |= names & set(_PRIVS)
    return result


def table_privileges(
    grants: dict[tuple[str, str], set[str]], database: str, table: str
) -> TablePrivileges:
    allowed: set[str] = set()
    for key in (("*", "*"), (database, "*"), (database, table)):
        allowed |= grants.get(key, set())
    return TablePrivileges(
        select="SELECT" in allowed,
        insert="INSERT" in allowed,
        update="UPDATE" in allowed,
        delete="DELETE" in allowed,
    )


async def introspect_mysql(
    engine: AsyncEngine, *, schema: str | None = None, table: str | None = None
) -> SchemaInfo:
    params: dict[str, Any] = {"table": table}
    async with engine.connect() as conn:
        await conn.execute(text("SET TRANSACTION READ ONLY"))
        database: str = (await conn.execute(text("SELECT DATABASE()"))).scalar_one()
        if schema not in (None, "public", database):
            # Only the connection's own database is in scope.
            await conn.rollback()
            return SchemaInfo(schemas=[], tables=[])
        tables = (await conn.execute(_TABLES, params)).mappings().all()
        columns = (await conn.execute(_COLUMNS, params)).mappings().all()
        keys = (await conn.execute(_KEYS, params)).mappings().all()
        try:
            checks = (await conn.execute(_CHECKS, params)).mappings().all()
        except Exception:  # older servers have no CHECK_CONSTRAINTS view
            checks = []
        indexes = (await conn.execute(_INDEXES, params)).mappings().all()
        grants = grants_by_target([str(r[0]) for r in (await conn.execute(text("SHOW GRANTS")))])
        await conn.rollback()
    if len(tables) > MAX_TABLES:
        from app.schema_introspection.service import IntrospectionError

        raise IntrospectionError(f"The database has more than {MAX_TABLES} tables.")

    cols: dict[str, list[ColumnInfo]] = defaultdict(list)
    for row in columns:
        extra = (row["extra"] or "").lower()
        default = row["col_default"]
        cols[row["table"]].append(
            ColumnInfo(
                name=row["name"],
                data_type=row["data_type"],
                category=type_category(row["data_type"]),
                nullable=row["nullable"] == "YES",
                # MariaDB reports an explicit NULL default as the string 'NULL'.
                has_default=default is not None and str(default).upper() != "NULL",
                is_identity="auto_increment" in extra,
                is_generated="generated" in extra,
                position=int(row["position"]),
            )
        )
    pks: dict[str, list[str]] = defaultdict(list)
    uniques: dict[tuple[str, str], list[str]] = defaultdict(list)
    fks: dict[tuple[str, str], dict[str, Any]] = {}
    for row in keys:
        t, name, kind = row["table"], row["name"], row["type"]
        if kind == "PRIMARY KEY":
            pks[t].append(row["col"])
        elif kind == "UNIQUE":
            uniques[t, name].append(row["col"])
        elif kind == "FOREIGN KEY":
            fk = fks.setdefault(
                (t, name),
                {"ref_schema": row["ref_schema"], "ref_table": row["ref_table"], "c": [], "r": []},
            )
            fk["c"].append(row["col"])
            fk["r"].append(row["ref_col"])
    index_cols: dict[tuple[str, str], list[str]] = defaultdict(list)
    index_unique: dict[tuple[str, str], bool] = {}
    for row in indexes:
        index_cols[row["table"], row["name"]].append(row["col"])
        index_unique[row["table"], row["name"]] = not int(row["non_unique"])

    result = []
    for row in tables:
        name = row["name"]
        result.append(
            TableInfo(
                schema_name=row["schema"],
                name=name,
                kind=_KINDS.get(row["kind"], "table"),
                estimated_rows=int(row["estimated_rows"]) if row["estimated_rows"] else None,
                privileges=table_privileges(grants, row["schema"], name),
                columns=cols.get(name, []),
                primary_key=pks.get(name, []),
                foreign_keys=[
                    ForeignKeyInfo(
                        name=fk_name,
                        columns=fk["c"],
                        ref_schema=fk["ref_schema"],
                        ref_table=fk["ref_table"],
                        ref_columns=fk["r"],
                    )
                    for (t, fk_name), fk in fks.items()
                    if t == name
                ],
                unique_constraints=[
                    ConstraintInfo(name=u_name, columns=c)
                    for (t, u_name), c in uniques.items()
                    if t == name
                ],
                check_constraints=[
                    ConstraintInfo(name=c["name"], definition=c["definition"])
                    for c in checks
                    if c["table"] == name
                ],
                indexes=[
                    IndexInfo(
                        name=i_name,
                        unique=index_unique[t, i_name],
                        primary=i_name == "PRIMARY",
                        definition=(
                            f"{'UNIQUE ' if index_unique[t, i_name] else ''}INDEX {i_name} "
                            f"({', '.join(c)})"
                        ),
                    )
                    for (t, i_name), c in index_cols.items()
                    if t == name
                ],
            )
        )
    return SchemaInfo(schemas=sorted({t.schema_name for t in result}), tables=result)
