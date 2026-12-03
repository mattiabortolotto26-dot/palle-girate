"""Palle Girate — webservice di prenotazione campi."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import db
from .api import admin, auth, me, public
from .errors import DomainError

STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.pool()
    yield
    db.close_pool()


app = FastAPI(
    title="Palle Girate — API prenotazione campi",
    version="1.0.0",
    description=(
        "Piattaforma web della società sportiva dilettantistica Palle Girate. "
        "Bacheca pubblica senza login; prenotazione riservata ai soci con tessera valida. "
        "Nessun pagamento online e nessuna email automatica."
    ),
    lifespan=lifespan,
)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError):
    return JSONResponse(status_code=exc.http_status, content={"code": exc.code, "message": exc.message})


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):
        content = exc.detail
    else:
        content = {"code": "ERRORE_HTTP", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=content)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(x) for x in first.get("loc", [])[1:])
    return JSONResponse(status_code=422, content={
        "code": "DATI_NON_VALIDI",
        "message": f"Dato non valido: {field or 'richiesta'} — {first.get('msg', '')}".strip(),
        "errors": [{"loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()],
    })


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")  # il token del link non esce mai nel Referer
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (public.router, auth.router, me.router, admin.router):
    app.include_router(r)


@app.get("/healthz", include_in_schema=False)
def healthz():
    with db.tx() as cur:
        cur.execute("SELECT 1")
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
