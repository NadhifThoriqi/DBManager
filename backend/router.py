from fastapi import APIRouter

from backend.api.v1 import pytable
from backend.api.v1 import pydatabase
from backend.api.v1 import auth

backend_run = APIRouter()

backend_run.include_router(auth.router)
backend_run.include_router(pydatabase.router)
backend_run.include_router(pytable.router)