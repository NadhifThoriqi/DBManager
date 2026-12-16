import os
import base64
import hashlib
from typing import Any
from datetime import timedelta, datetime, timezone

import jwt
from cryptography.fernet import Fernet, InvalidToken # pyright: ignore[reportMissingModuleSource]
from dotenv import load_dotenv
from fastapi import Response, HTTPException, Cookie, Request

from ..schemas.auth import SignInRequest

load_dotenv()

SECRET_KEY_VALUE = os.getenv("SECRET_KEY")
if not SECRET_KEY_VALUE or len(SECRET_KEY_VALUE) < 32:
    raise RuntimeError("SECRET_KEY wajib diisi minimal 32 karakter di environment variables!")
SECRET_KEY: str = SECRET_KEY_VALUE

IS_HTTPS = os.getenv("HTTPS_ONLY", "false").lower() == "true"
ALGORITHM = "HS256"

# Turunkan kunci 32-byte URL-safe untuk Fernet dari SECRET_KEY agar password terenkripsi di cookie
_FERNET = Fernet(base64.urlsafe_b64encode(hashlib.sha256(SECRET_KEY.encode()).digest()))


def _encrypt_secret(plain: str) -> str:
    return _FERNET.encrypt(plain.encode()).decode()


def _decrypt_secret(cipher: str) -> str:
    return _FERNET.decrypt(cipher.encode()).decode()


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=12))
    to_encode["exp"] = expire
    return str(jwt.encode(payload=to_encode, key=SECRET_KEY, algorithm=ALGORITHM))


async def masuk(response: Response, body: SignInRequest) -> str:
    token_data: dict[str, Any] = {
        "sub": body.user,
        "pw": _encrypt_secret(body.password),
        "db": body.db.value,
        "host": body.host,
        "port": body.port,
        "type": "access",
    }
    access_token = create_access_token(data=token_data, expires_delta=timedelta(hours=12))

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=43200,  # 12 jam (lebih aman untuk kredensial DB daripada 30 hari)
        samesite="strict",
        secure=IS_HTTPS,
        path="/",
    )
    return "Login berhasil"


async def get_cookie(request: Request, access_token: str | None = Cookie(None)) -> dict[str, Any]:
    if not access_token:
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")
    try:
        payload: dict[str, Any] = jwt.decode(access_token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access" or not payload.get("sub"):
            raise HTTPException(status_code=401, detail="Token tidak valid.")
        if "pw" in payload:
            payload["pw"] = _decrypt_secret(payload["pw"])

        # Daftarkan identitas user ke request.state untuk slowapi
        request.state.rate_key = f"{payload['sub']}@{payload.get('host', 'local')}"
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, InvalidToken) as e:
        raise HTTPException(status_code=401, detail="Sesi tidak valid atau kadaluwarsa.") from e


async def keluar(response: Response) -> None:
    response.delete_cookie(key="access_token", httponly=True, samesite="strict", path="/")