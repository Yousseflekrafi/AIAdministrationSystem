"""PostgreSQL schema introspection through pg_catalog (MySQL: see ``mysql.py``).

Runs in a READ ONLY transaction with the connection's own credentials, so it can
only ever see what the customer's database user is allowed to see. All statements
are static SQL with bound parameters.
"""

from collections import defaultdict
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.exceptions import AppError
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
_KINDS = {"r": "table", "p": "partitioned_table", "v": "view", "m": "materialized_view"}

# Static SQL fragments; the only inputs (:schema, :table) are bound parameters.
_SCOPE = """
    n.nspname NOT IN ('pg_catalog', 'information_schema')
    AND n.nspname NOT LIKE 'pg\\_toast%' AND n.nspname NOT LIKE 'pg\\_temp%'
    AND (CAST(:schema AS text) IS NULL OR n.nspname = :schema)
    AND (CAST(:table AS text) IS NULL OR c.relname = :table)
"""

_TABLES = text(
    f"""
    SELECT n.nspname AS schema, c.relname AS name, c.relkind::text AS kind,
           CASE WHEN c.reltuples < 0 THEN NULL ELSE c.reltuples::bigint END AS estimated_rows,
           has_table_privilege(c.oid, 'SELECT') AS can_select,
           has_table_privilege(c.oid, 'INSERT') AS can_insert,
           has_table_privilege(c.oid, 'UPDATE') AS can_update,
           has_table_privilege(c.oid, 'DELETE') AS can_delete
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm') AND {_SCOPE}
    ORDER BY 1, 2
    LIMIT {MAX_TABLES + 1}
    """
)

_COLUMNS = text(
    f"""
    SELECT n.nspname AS schema, c.relname AS table, a.attname AS name,
           format_type(a.atttypid, a.atttypmod) AS data_type,
           NOT a.attnotnull AS nullable, a.atthasdef AS has_default,
           a.attidentity <> '' AS is_identity, a.attgenerated <> '' AS is_generated,
           a.attnum AS position
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE a.attnum > 0 AND NOT a.attisdropped AND c.relkind IN ('r', 'p', 'v', 'm') AND {_SCOPE}
    ORDER BY 1, 2, a.attnum
    """
)

_CONSTRAINTS = text(
    f"""
    SELECT n.nspname AS schema, c.relname AS table, con.conname AS name, con.contype::text AS type,
           ARRAY(SELECT a.attname FROM unnest(con.conkey) WITH ORDINALITY k(attnum, ord)
                 JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
                 ORDER BY k.ord) AS columns,
           fn.nspname AS ref_schema, fc.relname AS ref_table,
           ARRAY(SELECT a.attname FROM unnest(con.confkey) WITH ORDINALITY k(attnum, ord)
                 JOIN pg_attribute a ON a.attrelid = con.confrelid AND a.attnum = k.attnum
                 ORDER BY k.ord) AS ref_columns,
           pg_get_constraintdef(con.oid) AS definition
    FROM pg_constraint con
    JOIN pg_class c ON c.oid = con.conrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_class fc ON fc.oid = con.confrelid
    LEFT JOIN pg_namespace fn ON fn.oid = fc.relnamespace
    WHERE con.contype IN ('p', 'f', 'u', 'c') AND {_SCOPE}
    ORDER BY 1, 2, 3
    """
)

_INDEXES = text(
    f"""
    SELECT n.nspname AS schema, c.relname AS table, i.relname AS name,
           ix.indisunique AS unique, ix.indisprimary AS primary,
           pg_get_indexdef(ix.indexrelid) AS definition
    FROM pg_index ix
    JOIN pg_class i ON i.oid = ix.indexrelid
    JOIN pg_class c ON c.oid = ix.indrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE {_SCOPE}
    ORDER BY 1, 2, 3
    """
)


class IntrospectionError(AppError):
    status_code = 502
    code = "INTROSPECTION_FAILED"
    message = "The database schema could not be read."


async def introspect(
    engine: AsyncEngine, *, schema: str | None = None, table: str | None = None
) -> SchemaInfo:
    if engine.dialect.name == "mysql":
        from app.schema_introspection.mysql import introspect_mysql

        return await introspect_mysql(engine, schema=schema, table=table)
    params = {"schema": schema, "table": table}
    async with engine.connect() as conn:
        await conn.execute(text("SET TRANSACTION READ ONLY"))
        tables = (await conn.execute(_TABLES, params)).mappings().all()
        if len(tables) > MAX_TABLES:
            raise IntrospectionError(
                f"The database has more than {MAX_TABLES} tables; filter by schema."
            )
        columns = (await conn.execute(_COLUMNS, params)).mappings().all()
        constraints = (await conn.execute(_CONSTRAINTS, params)).mappings().all()
        indexes = (await conn.execute(_INDEXES, params)).mappings().all()
        await conn.rollback()

    def key(row: Any) -> tuple[str, str]:
        return (row["schema"], row["table"])

    cols: dict[tuple[str, str], list[ColumnInfo]] = defaultdict(list)
    for row in columns:
        cols[key(row)].append(
            ColumnInfo(
                name=row["name"],
                data_type=row["data_type"],
                category=type_category(row["data_type"]),
                nullable=row["nullable"],
                has_default=row["has_default"],
                is_identity=row["is_identity"],
                is_generated=row["is_generated"],
                position=row["position"],
            )
        )
    pks: dict[tuple[str, str], list[str]] = {}
    fks: dict[tuple[str, str], list[ForeignKeyInfo]] = defaultdict(list)
    uniques: dict[tuple[str, str], list[ConstraintInfo]] = defaultdict(list)
    checks: dict[tuple[str, str], list[ConstraintInfo]] = defaultdict(list)
    for row in constraints:
        k = key(row)
        if row["type"] == "p":
            pks[k] = list(row["columns"])
        elif row["type"] == "f":
            fks[k].append(
                ForeignKeyInfo(
                    name=row["name"],
                    columns=list(row["columns"]),
                    ref_schema=row["ref_schema"],
                    ref_table=row["ref_table"],
                    ref_columns=list(row["ref_columns"]),
                )
            )
        elif row["type"] == "u":
            uniques[k].append(ConstraintInfo(name=row["name"], columns=list(row["columns"])))
        else:
            checks[k].append(ConstraintInfo(name=row["name"], definition=row["definition"]))
    idx: dict[tuple[str, str], list[IndexInfo]] = defaultdict(list)
    for row in indexes:
        idx[key(row)].append(
            IndexInfo(
                name=row["name"],
                unique=row["unique"],
                primary=row["primary"],
                definition=row["definition"],
            )
        )

    result = []
    for row in tables:
        k = (row["schema"], row["name"])
        result.append(
            TableInfo(
                schema_name=row["schema"],
                name=row["name"],
                kind=_KINDS.get(row["kind"], "table"),
                estimated_rows=row["estimated_rows"],
                privileges=TablePrivileges(
                    select=row["can_select"],
                    insert=row["can_insert"],
                    update=row["can_update"],
                    delete=row["can_delete"],
                ),
                columns=cols.get(k, []),
                primary_key=pks.get(k, []),
                foreign_keys=fks.get(k, []),
                unique_constraints=uniques.get(k, []),
                check_constraints=checks.get(k, []),
                indexes=idx.get(k, []),
            )
        )
    return SchemaInfo(schemas=sorted({t.schema_name for t in result}), tables=result)
