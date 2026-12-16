import os
import re
from pathlib import Path
from typing import Any, Callable, TypeVar

from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine

F = TypeVar("F", bound=Callable[..., Any])

_PROTECTED_MYSQL_DBS = {"information_schema", "mysql", "performance_schema", "sys", "phpmyadmin"}
_PROTECTED_PG_DBS = {"postgres", "template0", "template1"}
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")

DIREKTORI_DB: Path = Path(__file__).resolve().parents[3] / "sql"
DIREKTORI_DB.mkdir(parents=True, exist_ok=True)


def validate_db_name(name: str) -> str:
    if not _IDENTIFIER_RE.match(name):
        raise ValueError(
            f"Identifier tidak valid: '{name}'. Awali huruf/underscore, maks 63 karakter alfanumerik."
        )
    return name


def _make_engine(
    driver: str,
    host: str,
    user: str,
    password: str,
    port: int,
    database: str | None = None,
    autocommit: bool = False,
) -> AsyncEngine:
    url = URL.create(
        drivername=driver,
        username=user,
        password=password or None,
        host=host,
        port=port,
        database=database,
    )
    kwargs: dict[str, Any] = {"poolclass": NullPool}
    if autocommit:
        kwargs["isolation_level"] = "AUTOCOMMIT"
    return create_async_engine(url, **kwargs)


class _BaseDBAction:
    def __init__(
        self,
        db_name: str = "",
        user: str = "root",
        password: str = "",
        host: str = "localhost",
        port: int | None = None,
    ) -> None:
        self.db_name = validate_db_name(db_name) if db_name else ""
        self.user = user
        self.password = password
        self.host = host
        self.port = port


class Create(_BaseDBAction):
    async def sqlite(self) -> str:
        engine = create_async_engine(
            f"sqlite+aiosqlite:///{DIREKTORI_DB}/{self.db_name}.db",
            poolclass=NullPool,
        )
        try:
            async with engine.connect():
                pass
            return f"Database SQLite '{self.db_name}.db' berhasil dibuat/dihubungkan."
        finally:
            await engine.dispose()

    async def mysql(self) -> str:
        engine = _make_engine("mysql+asyncmy", self.host, self.user, self.password, self.port or 3306)
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{self.db_name}`"))
            return f"Database MySQL '{self.db_name}' berhasil dibuat."
        finally:
            await engine.dispose()

    async def postgresql(self) -> str:
        engine = _make_engine(
            "postgresql+asyncpg", self.host, self.user, self.password, self.port or 5432, "postgres", autocommit=True
        )
        try:
            async with engine.connect() as conn:
                try:
                    await conn.execute(text(f'CREATE DATABASE "{self.db_name}"'))
                    return f"Database PostgreSQL '{self.db_name}' berhasil dibuat."
                except ProgrammingError:
                    return f"Database PostgreSQL '{self.db_name}' sudah ada."
        finally:
            await engine.dispose()


class Show(_BaseDBAction):
    async def sqlite(self) -> tuple[int, list[str]]:
        if not DIREKTORI_DB.exists():
            return 0, []
        files = sorted(f.stem for f in DIREKTORI_DB.glob("*.db"))
        return len(files), files

    async def mysql(self) -> tuple[int, list[str]]:
        engine = _make_engine("mysql+asyncmy", self.host, self.user, self.password, self.port or 3306)
        try:
            async with engine.connect() as conn:
                rows = [r[0] for r in (await conn.execute(text("SHOW DATABASES"))).fetchall()]
            return len(rows), rows
        finally:
            await engine.dispose()

    async def postgresql(self) -> tuple[int, list[str]]:
        engine = _make_engine(
            "postgresql+asyncpg", self.host, self.user, self.password, self.port or 5432, "postgres"
        )
        try:
            async with engine.connect() as conn:
                res = await conn.execute(text("SELECT datname FROM pg_database WHERE datistemplate = false"))
                rows = [r[0] for r in res.fetchall()]
            return len(rows), rows
        finally:
            await engine.dispose()


class Delete(_BaseDBAction):
    async def sqlite(self) -> str:
        target = (DIREKTORI_DB / f"{self.db_name}.db").resolve()
        if target.parent != DIREKTORI_DB.resolve():
            raise ValueError("Path database tidak valid.")
        if not target.exists():
            return f"File database '{self.db_name}' tidak ditemukan."
        try:
            os.remove(target)
            return f"Database SQLite '{self.db_name}' berhasil dihapus."
        except PermissionError as e:
            raise ValueError("File sedang digunakan oleh proses lain.") from e

    async def mysql(self) -> str:
        if self.db_name.lower() in _PROTECTED_MYSQL_DBS:
            raise ValueError(f"Database '{self.db_name}' dilindungi sistem dan tidak boleh dihapus.")
        engine = _make_engine("mysql+asyncmy", self.host, self.user, self.password, self.port or 3306)
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f"DROP DATABASE IF EXISTS `{self.db_name}`"))
            return f"Database MySQL '{self.db_name}' berhasil dihapus."
        finally:
            await engine.dispose()

    async def postgresql(self) -> str:
        if self.db_name.lower() in _PROTECTED_PG_DBS:
            raise ValueError(f"Database '{self.db_name}' dilindungi sistem dan tidak boleh dihapus.")
        engine = _make_engine(
            "postgresql+asyncpg", self.host, self.user, self.password, self.port or 5432, "postgres", autocommit=True
        )
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{self.db_name}" WITH (FORCE)'))
            return f"Database PostgreSQL '{self.db_name}' berhasil dihapus."
        finally:
            await engine.dispose()