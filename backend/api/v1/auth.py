from typing import Any
from fastapi import APIRouter, Response, Request
from backend.services import auth
from backend.schemas.auth import SignInRequest, AuthMessageResponse
from backend.core.limiter import limit, login_rate_limit_key

router = APIRouter(prefix="/auth", tags=["Backend - Auth"])


@router.post("/signin", response_model=Any, summary="User Sign In / Login")
@limit("5/minute", key_func=login_rate_limit_key)
async def sign_in(request: Request, response: Response, body: SignInRequest) -> Any:
    return await auth.masuk(response, body)


@router.post("/logout", response_model=AuthMessageResponse, summary="User Log Out")
async def log_out(response: Response) -> AuthMessageResponse:
    await auth.keluar(response)
    return AuthMessageResponse(message="Berhasil keluar dari sistem.")