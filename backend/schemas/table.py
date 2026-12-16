from typing import Any
from pydantic import BaseModel, Field, field_validator
from ..core.enums import Indeks
from ..services.pydatabase import validate_db_name


class EngineConfig(BaseModel):
    db_name: str = Field(..., description="Nama database (SQLite tanpa .db atau dengan .db)")

    @field_validator("db_name")
    @classmethod
    def _check_db(cls, v: str) -> str:
        return validate_db_name(v.removesuffix(".db"))


class TableBaseRequest(EngineConfig):
    table_name: str = Field(..., description="Nama tabel")

    @field_validator("table_name")
    @classmethod
    def _check_table(cls, v: str) -> str:
        return validate_db_name(v)


class MessageResponse(BaseModel):
    message: str


class ListTablesResponse(BaseModel):
    total: int
    tables: list[str]


class TableStructureResponse(BaseModel):
    table_name: str
    columns: list[dict[str, Any]]


class TableContentResponse(BaseModel):
    table_name: str
    limit: int
    rows: list[dict[str, Any]]


class ListTablesRequest(EngineConfig):
    pass


class InspectStructureRequest(TableBaseRequest):
    pass


class ViewContentRequest(TableBaseRequest):
    limit: int = Field(default=10, ge=1, le=1000)


class ColumnDefinition(BaseModel):
    type: str = Field(..., description="Contoh: VARCHAR(100), INTEGER, FLOAT")
    index: Indeks = Field(default=Indeks.NONE)


class CreateTableRequest(TableBaseRequest):
    columns_def: dict[str, ColumnDefinition]


class AddColumnRequest(TableBaseRequest):
    column_name: str
    column_type: str

    @field_validator("column_name")
    @classmethod
    def _check_col(cls, v: str) -> str:
        return validate_db_name(v)


class InsertDataRequest(TableBaseRequest):
    data: dict[str, Any]


class UpdateDataRequest(TableBaseRequest):
    update_values: dict[str, Any]
    where: dict[str, Any] = Field(..., min_length=1, description="Filter kesetaraan kolom: {'id': 1}")


class DeleteRowRequest(TableBaseRequest):
    where: dict[str, Any] = Field(..., min_length=1, description="Filter kesetaraan kolom: {'id': 3}")


class ClearTableRequest(TableBaseRequest):
    pass


class DropTableRequest(TableBaseRequest):
    pass