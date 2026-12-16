import re
from typing import Any
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Connection, MetaData, Table, Column, inspect, select, text, and_,
    Date, DateTime, Time, Integer, Float, Numeric, Boolean, Uuid,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine

from .pydatabase import validate_db_name, DIREKTORI_DB
from ..schemas.auth import TypeDB
from ..core.enums import Indeks

_ALLOWED_COL_TYPE_RE = re.compile(
    r"^(INTEGER|INT|BIGINT|SMALLINT|FLOAT|REAL|DOUBLE|BOOLEAN|BOOL|TEXT|NUMERIC|DECIMAL|DATE|DATETIME|TIMESTAMP|VARCHAR\(\d{1,4}\))$",
    re.IGNORECASE,
)


def coerce_value(value: Any, col_type: Any) -> Any:
    if value is None or not isinstance(value, str):
        return value
    try:
        if isinstance(col_type, DateTime):
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if getattr(col_type, "timezone", False) else dt.replace(tzinfo=None)
        if isinstance(col_type, Date):
            return date.fromisoformat(value[:10])
        if isinstance(col_type, Time):
            return time.fromisoformat(value)
        if isinstance(col_type, (Uuid, PG_UUID)):
            return UUID(value)
        if isinstance(col_type, Float):
            return float(value)
        if isinstance(col_type, Numeric):
            return Decimal(value)
        if isinstance(col_type, Integer):
            return int(value)
        if isinstance(col_type, Boolean):
            return value.lower() in ("true", "1", "yes")
    except (ValueError, TypeError) as e:
        raise ValueError(f"Nilai '{value}' tidak valid untuk tipe {col_type}: {e}") from e
    return value


class GetEngine:
    def __init__(
        self,
        db_name: str,
        host: str | None = "localhost",
        port: int | None = None,
        user: str | None = "root",
        password: str | None = "",
    ) -> None:
        self.db_name = validate_db_name(db_name.removesuffix(".db"))
        self.host = host or "localhost"
        self.port = port
        self.user = user or "root"
        self.password = password or None

    async def sqlite(self) -> AsyncEngine:
        return create_async_engine(
            f"sqlite+aiosqlite:///{DIREKTORI_DB}/{self.db_name}.db",
            poolclass=NullPool,
        )

    async def mysql(self) -> AsyncEngine:
        url = URL.create("mysql+asyncmy", self.user, self.password, self.host, self.port or 3306, self.db_name)
        return create_async_engine(url, poolclass=NullPool)

    async def postgresql(self) -> AsyncEngine:
        url = URL.create("postgresql+asyncpg", self.user, self.password, self.host, self.port or 5432, self.db_name)
        return create_async_engine(url, poolclass=NullPool)


def _reflect_table(sync_conn: Connection, table_name: str) -> Table:
    safe_name = validate_db_name(table_name)
    metadata = MetaData()
    metadata.reflect(bind=sync_conn, only=[safe_name])
    if safe_name not in metadata.tables:
        raise ValueError(f"Tabel '{safe_name}' tidak ditemukan di database.")
    return metadata.tables[safe_name]


def _build_where_clause(table: Table, where: dict[str, Any]) -> Any:
    if not where:
        raise ValueError("Kondisi filter (where) tidak boleh kosong.")
    clauses: list[Any] = []
    for col_name, raw_val in where.items():
        if col_name not in table.c:
            raise ValueError(f"Kolom filter '{col_name}' tidak ditemukan di tabel '{table.name}'.")
        col = table.c[col_name]
        clauses.append(col.is_(None) if raw_val is None else (col == coerce_value(raw_val, col.type)))
    return and_(*clauses)


async def list_tables(engine: AsyncEngine) -> list[str]:
    try:
        async with engine.begin() as conn:
            return await conn.run_sync(lambda c: inspect(c).get_table_names())
    finally:
        await engine.dispose()


async def inspect_table_structure(engine: AsyncEngine, table_name: str) -> list[dict[str, Any]]:
    safe_name = validate_db_name(table_name)

    def _inspect(sync_conn: Connection) -> list[dict[str, Any]]:
        insp = inspect(sync_conn)
        if not insp.has_table(safe_name):
            raise ValueError(f"Tabel '{safe_name}' tidak ditemukan.")
        pk_cols = set(insp.get_pk_constraint(safe_name).get("constrained_columns", []))
        fk_map = {
            local_col: {"referred_table": fk["referred_table"], "referred_column": ref_col}
            for fk in insp.get_foreign_keys(safe_name)
            for local_col, ref_col in zip(fk["constrained_columns"], fk["referred_columns"])
        }
        return [
            {
                "name": col["name"],
                "type": col["type"],
                "primary_key": "Y" if col["name"] in pk_cols else "N",
                "nullable": col["nullable"],
                "autoincrement": col.get("autoincrement"),
                "default": col.get("default"),
                "comment": col.get("comment"),
                "foreign_key": fk_map.get(col["name"]),
            }
            for col in insp.get_columns(safe_name)
        ]

    try:
        async with engine.begin() as conn:
            return await conn.run_sync(_inspect)
    finally:
        await engine.dispose()


async def view_table_content(engine: AsyncEngine, table_name: str, limit: int = 10) -> list[dict[str, Any]]:
    def _select(sync_conn: Connection) -> list[dict[str, Any]]:
        tbl = _reflect_table(sync_conn, table_name)
        rows = sync_conn.execute(select(tbl).limit(limit)).mappings().all()
        return [dict(r) for r in rows]

    try:
        async with engine.begin() as conn:
            return await conn.run_sync(_select)
    finally:
        await engine.dispose()


async def create_dynamic_table(engine: AsyncEngine, table_name: str, columns_def: dict[str, Any]) -> str:
    safe_name = validate_db_name(table_name)
    metadata = MetaData()
    columns: list[Column[Any]] = []

    for col_name, (col_type, col_index) in columns_def.items():
        safe_col = validate_db_name(col_name)
        is_pk = safe_col.lower() == "id" or col_index == Indeks.PRIMARY
        is_uniq = not is_pk and col_index == Indeks.UNIQUE
        is_idx = not is_pk and not is_uniq and col_index in (Indeks.INDEX, Indeks.FULLTEXT, Indeks.SPATIAL)
        columns.append(Column(safe_col, col_type, primary_key=is_pk, index=is_idx, unique=is_uniq))

    Table(safe_name, metadata, *columns)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
        return f"Sukses: Tabel '{safe_name}' berhasil dibuat!"
    finally:
        await engine.dispose()


async def add_new_column(engine: AsyncEngine, table_name: str, column_name: str, column_type: str) -> str:
    safe_col = validate_db_name(column_name)
    clean_type = column_type.strip().upper()
    if not _ALLOWED_COL_TYPE_RE.match(clean_type):
        raise ValueError(f"Tipe kolom '{column_type}' tidak diizinkan.")

    def _alter(sync_conn: Connection) -> None:
        tbl = _reflect_table(sync_conn, table_name)
        prep = sync_conn.dialect.identifier_preparer
        sync_conn.execute(text(f"ALTER TABLE {prep.quote(tbl.name)} ADD COLUMN {prep.quote(safe_col)} {clean_type}"))

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_alter)
        return f"Sukses: Kolom '{safe_col}' ({clean_type}) ditambahkan ke tabel '{table_name}'."
    finally:
        await engine.dispose()


async def insert_dynamic_data(engine: AsyncEngine, table_name: str, data: dict[str, Any]) -> str:
    def _insert(sync_conn: Connection) -> None:
        tbl = _reflect_table(sync_conn, table_name)
        payload = {k: coerce_value(v, tbl.c[k].type) for k, v in data.items() if k in tbl.c}
        if not payload:
            raise ValueError("Tidak ada kolom yang cocok untuk dimasukkan ke dalam tabel.")
        sync_conn.execute(tbl.insert().values(**payload))

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_insert)
        return f"Sukses: Data berhasil ditambahkan ke tabel '{table_name}'."
    finally:
        await engine.dispose()


async def update_table_data(
    engine: AsyncEngine,
    table_name: str,
    update_values: dict[str, Any],
    where: dict[str, Any],
) -> str:
    def _update(sync_conn: Connection) -> int:
        tbl = _reflect_table(sync_conn, table_name)
        payload = {k: coerce_value(v, tbl.c[k].type) for k, v in update_values.items() if k in tbl.c}
        if not payload:
            raise ValueError("Tidak ada kolom valid untuk diperbarui.")
        clause = _build_where_clause(tbl, where)
        return sync_conn.execute(tbl.update().where(clause).values(**payload)).rowcount

    try:
        async with engine.begin() as conn:
            row_count = await conn.run_sync(_update)
        return f"Sukses: {row_count} baris data pada tabel '{table_name}' berhasil diperbarui."
    finally:
        await engine.dispose()


async def delete_one_row(engine: AsyncEngine, table_name: str, where: dict[str, Any]) -> str:
    def _delete(sync_conn: Connection) -> int:
        tbl = _reflect_table(sync_conn, table_name)
        clause = _build_where_clause(tbl, where)
        return sync_conn.execute(tbl.delete().where(clause)).rowcount

    try:
        async with engine.begin() as conn:
            rowcount = await conn.run_sync(_delete)
        if rowcount == 0:
            raise ValueError(f"Tidak ada data yang cocok di tabel '{table_name}'.")
        return f"Sukses: {rowcount} baris data berhasil dihapus dari tabel '{table_name}'."
    finally:
        await engine.dispose()


async def clear_table_data(engine: AsyncEngine, table_name: str, db_type: TypeDB) -> str:
    def _clear(sync_conn: Connection) -> None:
        tbl = _reflect_table(sync_conn, table_name)
        quoted = sync_conn.dialect.identifier_preparer.quote(tbl.name)
        if db_type == TypeDB.SQLITE:
            sync_conn.execute(text(f"DELETE FROM {quoted}"))
            try:
                sync_conn.execute(text("DELETE FROM sqlite_sequence WHERE name = :tbl"), {"tbl": tbl.name})
            except Exception:
                pass
        else:
            sync_conn.execute(text(f"TRUNCATE TABLE {quoted}"))

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_clear)
        return f"Sukses: Semua data di dalam tabel '{table_name}' berhasil dikosongkan."
    finally:
        await engine.dispose()


async def drop_table(engine: AsyncEngine, table_name: str, db_type: TypeDB) -> str:
    def _drop(sync_conn: Connection) -> None:
        tbl = _reflect_table(sync_conn, table_name)
        quoted = sync_conn.dialect.identifier_preparer.quote(tbl.name)
        suffix = " CASCADE" if db_type == TypeDB.POSTGRESQL else ""
        sync_conn.execute(text(f"DROP TABLE {quoted}{suffix}"))

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_drop)
        return f"Sukses: Tabel '{table_name}' berhasil dihapus secara permanen!"
    finally:
        await engine.dispose()