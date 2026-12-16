from pydantic import BaseModel, Field, field_validator
from ..services.pydatabase import validate_db_name


class DBNameRequest(BaseModel):
    db_name: str = Field(..., description="Nama database (huruf, angka, underscore)")

    @field_validator("db_name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return validate_db_name(v.removesuffix(".db"))


# Alias agar kompatibel dengan router tanpa duplikasi kelas
CreateSQLiteRequest = DBNameRequest
CreateServerDBRequest = DBNameRequest
DeleteSQLiteRequest = DBNameRequest
DeleteServerDBRequest = DBNameRequest


class MessageResponse(BaseModel):
    message: str


class ShowSQLiteResponse(BaseModel):
    total: int
    databases: list[str]


class ShowServerDBResponse(BaseModel):
    total: int
    databases: list[str]