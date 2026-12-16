import os
import sys
import json
from pathlib import Path
from collections.abc import Mapping
from typing import Any, cast
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from pydantic import BaseModel
from fastapi import FastAPI, Request, Response, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import frontend
from backend.router import backend_run
from backend.core.limiter import limiter
from backend.schemas.common import ApiResponse


if sys.version_info < (3, 11):
    sys.exit("Error: Aplikasi ini membutuhkan Python 3.11+ (diuji pada Python 3.12.3).")

load_dotenv()


@asynccontextmanager
async def lifespan(life_app: FastAPI):
    print(f"Aplikasi {life_app.title} sedang berjalan...")
    yield
    print("Aplikasi sedang dimatikan...")


app = FastAPI(
    title="DBManager",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]

origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:2606").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["DELETE", "GET", "POST", "PUT", "PATCH"],
    allow_headers=["*"],
)


def pydantic_json_response(
    content: BaseModel,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> Response:
    return Response(
        content=content.model_dump_json(),
        status_code=status_code,
        headers=headers,
        media_type="application/json",
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> Response:
    body = ApiResponse[None](status="error", message=str(exc), data=None)
    return pydantic_json_response(body, status_code=status.HTTP_400_BAD_REQUEST)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> Response:
    body = ApiResponse[None](status="error", message=str(exc.detail), data=None)
    return pydantic_json_response(body, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> Response:
    first_err = exc.errors()[0]
    field = ".".join(str(loc) for loc in first_err["loc"] if loc != "body")
    msg = f"Input tidak valid pada '{field}': {first_err['msg']}"
    body = ApiResponse[None](status="error", message=msg, data=None)
    return pydantic_json_response(body, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
    # Log error asli di sisi server saja, jangan kirim ke client
    print(f"[INTERNAL ERROR] {request.method} {request.url.path}: {exc!r}")
    body = ApiResponse[None](status="error", message="Terjadi kesalahan internal pada server.", data=None)
    return pydantic_json_response(body, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@app.middleware("http")
async def extract_login_identifier(request: Request, call_next: Any) -> Any:
    if request.url.path.endswith("/auth/signin") and request.method == "POST":
        try:
            data = json.loads(await request.body())
            if isinstance(data, dict):
                payload = cast(dict[str, Any], data)
                ident = payload.get("username") or payload.get("user") or ""
                request.state.login_username = str(ident).strip().lower()
        except Exception:
            pass
    return await call_next(request)


BASE_DIR = Path(__file__).resolve().parent
app.mount("/assets", StaticFiles(directory=BASE_DIR / "frontend/assets"), name="assets")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "version": "1.0.0"}


app.include_router(backend_run)
app.include_router(frontend.run)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=2606,
        workers=4,
        root_path="/thorix",  # Pindahkan ke sini
    )  # nosec