from typing import Any
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import Integer, Float, Boolean, Text, String, Numeric, Date, DateTime
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.services import pytable as pt
from backend.services import auth
from backend.schemas.auth import TypeDB
from backend.schemas.table import (
    MessageResponse, ListTablesRequest, ListTablesResponse,
    TableStructureResponse, TableContentResponse, InspectStructureRequest,
    ViewContentRequest, CreateTableRequest, AddColumnRequest,
    InsertDataRequest, UpdateDataRequest, DeleteRowRequest,
    ClearTableRequest, DropTableRequest,
)

router = APIRouter(prefix="/table", tags=["Backend - Table Operations"])

_TYPE_MAP: dict[str, type[Any]] = {
    "INTEGER": Integer, "INT": Integer,
    "FLOAT": Float, "REAL": Float, "DOUBLE": Float,
    "BOOLEAN": Boolean, "BOOL": Boolean,
    "TEXT": Text,
    "NUMERIC": Numeric, "DECIMAL": Numeric,
    "DATE": Date,
    "DATETIME": DateTime, "TIMESTAMP": DateTime,
}


def _get_db_type(payload: dict[str, Any] = Depends(auth.get_cookie)) -> TypeDB:
    db_raw = payload.get("db")
    if not db_raw:
        raise HTTPException(status_code=400, detail="Informasi database ('db') tidak ditemukan di cookie.")
    try:
        return TypeDB(str(db_raw).lower())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"db_type '{db_raw}' tidak dikenal.") from e


async def _get_engine(
    body: ListTablesRequest,
    payload: dict[str, Any] = Depends(auth.get_cookie),
    db_type: TypeDB = Depends(_get_db_type),
) -> AsyncEngine:
    ge = pt.GetEngine(
        db_name=body.db_name,
        host=payload.get("host"),
        port=payload.get("port"),
        user=payload.get("sub"),
        password=payload.get("pw"),
    )
    if db_type == TypeDB.SQLITE:
        return await ge.sqlite()
    if db_type == TypeDB.MYSQL:
        return await ge.mysql()
    return await ge.postgresql()


def _resolve_column_type(type_str: str) -> Any:
    t = type_str.strip().upper()
    if t.startswith("VARCHAR"):
        raw_len = t.removeprefix("VARCHAR").strip("() ")
        return String(int(raw_len) if raw_len.isdigit() else 255)
    return _TYPE_MAP.get(t, Text)()


@router.post("/list", response_model=ListTablesResponse)
async def list_table(engine: AsyncEngine = Depends(_get_engine)) -> ListTablesResponse:
    tables = await pt.list_tables(engine)
    return ListTablesResponse(total=len(tables), tables=tables)


@router.post("/structure", response_model=TableStructureResponse)
async def inspect_structure(
    body: InspectStructureRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> TableStructureResponse:
    raw_columns: list[dict[str, Any]] = await pt.inspect_table_structure(engine, body.table_name)
    columns: list[dict[str, Any]] = [{**col, "type": str(col["type"])} for col in raw_columns]
    return TableStructureResponse(table_name=body.table_name, columns=columns)


@router.post("/content", response_model=TableContentResponse)
async def view_content(
    body: ViewContentRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> TableContentResponse:
    rows = await pt.view_table_content(engine, body.table_name, limit=body.limit)
    return TableContentResponse(table_name=body.table_name, limit=body.limit, rows=rows)


@router.post("/create", response_model=MessageResponse)
async def create_table(
    body: CreateTableRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> MessageResponse:
    if not body.columns_def:
        raise ValueError("Minimal satu kolom harus didefinisikan")
    columns_def = {
        col_name: (_resolve_column_type(col_data.type), col_data.index)
        for col_name, col_data in body.columns_def.items()
    }
    return MessageResponse(message=await pt.create_dynamic_table(engine, body.table_name, columns_def))


@router.post("/column/add", response_model=MessageResponse)
async def add_column(
    body: AddColumnRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> MessageResponse:
    return MessageResponse(
        message=await pt.add_new_column(engine, body.table_name, body.column_name, body.column_type)
    )


@router.post("/insert", response_model=MessageResponse)
async def insert_data(
    body: InsertDataRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> MessageResponse:
    return MessageResponse(message=await pt.insert_dynamic_data(engine, body.table_name, body.data))


@router.put("/update", response_model=MessageResponse)
async def update_data(
    body: UpdateDataRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> MessageResponse:
    return MessageResponse(
        message=await pt.update_table_data(
            engine, body.table_name, body.update_values, body.where
        )
    )


@router.delete("/row", response_model=MessageResponse)
async def delete_row(
    body: DeleteRowRequest,
    engine: AsyncEngine = Depends(_get_engine),
) -> MessageResponse:
    return MessageResponse(
        message=await pt.delete_one_row(
            engine, body.table_name, body.where
        )
    )


@router.delete("/clear", response_model=MessageResponse)
async def clear_table(
    body: ClearTableRequest,
    engine: AsyncEngine = Depends(_get_engine),
    db_type: TypeDB = Depends(_get_db_type),
) -> MessageResponse:
    return MessageResponse(message=await pt.clear_table_data(engine, body.table_name, db_type=db_type))


@router.delete("/drop", response_model=MessageResponse)
async def drop_table(
    body: DropTableRequest,
    engine: AsyncEngine = Depends(_get_engine),
    db_type: TypeDB = Depends(_get_db_type),
) -> MessageResponse:
    return MessageResponse(message=await pt.drop_table(engine, body.table_name, db_type))