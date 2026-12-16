from enum import StrEnum
from pydantic import BaseModel, Field


class TypeDB(StrEnum):
    SQLITE = "sqlite"
    MYSQL = "mysql"
    POSTGRESQL = "postgresql"


class UserBase(BaseModel):
    user: str = Field(..., min_length=1, max_length=64)
    db: TypeDB
    host: str = Field(default="localhost", min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)


class SignInRequest(UserBase):
    password: str = Field(default="")


class AuthMessageResponse(BaseModel):
    message: str