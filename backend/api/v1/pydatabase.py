from typing import Any
from fastapi import APIRouter, Depends, HTTPException

from backend.schemas.database import (
    CreateSQLiteRequest, CreateServerDBRequest,
    DeleteSQLiteRequest, DeleteServerDBRequest,
    MessageResponse, ShowSQLiteResponse, ShowServerDBResponse,
)
from backend.services import auth
from backend.services.pydatabase import Create, Show, Delete

router = APIRouter(prefix="/database", tags=["Backend - Database Management"])


def _db_creds(payload: dict[str, Any] = Depends(auth.get_cookie)) -> dict[str, Any]:
    required = ("sub", "pw", "host", "port")
    if any(k not in payload for k in required):
        raise HTTPException(status_code=401, detail="Sesi kredensial database tidak lengkap.")
    return {
        "user": payload["sub"],
        "password": payload["pw"],
        "host": payload["host"],
        "port": payload["port"],
    }


# ── CREATE ─────────────────────────────────────
@router.post("/create/sqlite", response_model=MessageResponse)
async def create_sqlite(
    body: CreateSQLiteRequest,
    _: dict[str, Any] = Depends(auth.get_cookie),
) -> MessageResponse:
    return MessageResponse(message=await Create(db_name=body.db_name).sqlite())


@router.post("/create/mysql", response_model=MessageResponse)
async def create_mysql(
    body: CreateServerDBRequest,
    creds: dict[str, Any] = Depends(_db_creds),
) -> MessageResponse:
    return MessageResponse(message=await Create(db_name=body.db_name, **creds).mysql())


@router.post("/create/postgresql", response_model=MessageResponse)
async def create_postgresql(
    body: CreateServerDBRequest,
    creds: dict[str, Any] = Depends(_db_creds),
) -> MessageResponse:
    return MessageResponse(message=await Create(db_name=body.db_name, **creds).postgresql())


# ── SHOW ───────────────────────────────────────
@router.get("/show/sqlite", response_model=ShowSQLiteResponse)
async def show_sqlite(_: dict[str, Any] = Depends(auth.get_cookie)) -> ShowSQLiteResponse:
    total, files = await Show().sqlite()
    return ShowSQLiteResponse(total=total, databases=files)


@router.get("/show/mysql", response_model=ShowServerDBResponse)
async def show_mysql(creds: dict[str, Any] = Depends(_db_creds)) -> ShowServerDBResponse:
    total, databases = await Show(**creds).mysql()
    return ShowServerDBResponse(total=total, databases=databases)


@router.get("/show/postgresql", response_model=ShowServerDBResponse)
async def show_postgresql(creds: dict[str, Any] = Depends(_db_creds)) -> ShowServerDBResponse:
    total, databases = await Show(**creds).postgresql()
    return ShowServerDBResponse(total=total, databases=databases)


# ── DELETE ─────────────────────────────────────
@router.delete("/delete/sqlite", response_model=MessageResponse)
async def delete_sqlite(
    body: DeleteSQLiteRequest,
    _: dict[str, Any] = Depends(auth.get_cookie),
) -> MessageResponse:
    return MessageResponse(message=await Delete(db_name=body.db_name).sqlite())


@router.delete("/delete/mysql", response_model=MessageResponse)
async def delete_mysql(
    body: DeleteServerDBRequest,
    creds: dict[str, Any] = Depends(_db_creds),
) -> MessageResponse:
    return MessageResponse(message=await Delete(db_name=body.db_name, **creds).mysql())


@router.delete("/delete/postgresql", response_model=MessageResponse)
async def delete_postgresql(
    body: DeleteServerDBRequest,
    creds: dict[str, Any] = Depends(_db_creds),
) -> MessageResponse:
    return MessageResponse(message=await Delete(db_name=body.db_name, **creds).postgresql())