from collections.abc import Callable
from typing import Any, TypeVar
from fastapi import Request
from slowapi import Limiter
from slowapi.extension import StrOrCallableStr
from slowapi.util import get_remote_address

F = TypeVar("F", bound=Callable[..., Any])


def rate_limit_key(request: Request) -> str:
    user_ident: str | None = getattr(request.state, "rate_key", None)
    return user_ident if user_ident else get_remote_address(request)


def login_rate_limit_key(request: Request) -> str:
    ip = get_remote_address(request)
    username: str = getattr(request.state, "login_username", "")
    return f"{ip}:{username}" if username else ip


# Otomatis membatasi semua endpoint (mis. 60 req/menit per user terautentikasi / IP)
limiter = Limiter(key_func=rate_limit_key, default_limits=["60/minute"])


def limit(
    limit_value: StrOrCallableStr,
    key_func: Callable[[Request], str] | None = None,
    **kwargs: Any,
) -> Callable[[F], F]:
    return limiter.limit(limit_value=limit_value, key_func=key_func, **kwargs)  # type: ignore[return-value]