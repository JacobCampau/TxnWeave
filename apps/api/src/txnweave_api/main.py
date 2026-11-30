import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from txnweave_api.db.database import init_db
from txnweave_api.routes import documents, graphs, imports, investigations, layout, settings
from txnweave_api.services.errors import AppError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()  # create the database file and tables on startup (B1)
    yield


app = FastAPI(title="TxnWeave API", lifespan=lifespan)

# All endpoints are prefixed /api.
app.include_router(investigations.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(graphs.router, prefix="/api")
app.include_router(imports.router, prefix="/api")
app.include_router(layout.router, prefix="/api")


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, error: AppError) -> JSONResponse:
    """The app error body: {"detail": {"code": ..., "message": ..., ...extra}} (api.md)."""
    return JSONResponse(status_code=error.status_code, content={"detail": error.detail})


# A run of 12 or more digits in an error location could be a card number.
_LONG_DIGITS = re.compile(r"[0-9]{12,}")


def _safe_loc(loc: tuple) -> list:
    """An error's location path. A bad dict key (for example a layout node ID) appears in it as
    sent, so long digit runs are masked like card numbers elsewhere (B13)."""
    return [_LONG_DIGITS.sub("…", part) if isinstance(part, str) else part for part in loc]


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, error: RequestValidationError) -> JSONResponse:
    """FastAPI's standard 422 body, minus the `input` echo, so a card number sent in a bad
    request is never sent back (BD8, B13)."""
    errors = [
        {key: (_safe_loc(value) if key == "loc" else value) for key, value in item.items() if key != "input"}
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.get("/api/hello")
def hello_world():
    return {"message": "Hello World"}
