import logging
import threading
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import get_settings
from app.core.db import init_db
from app.rag.engine import warm_up
from app.services.llm import LLMError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("careerpilot")


def _warm_up() -> None:
    try:
        warm_up()
    except Exception:
        log.exception("model warm-up failed; models will load on first use")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Loads the embedding models without delaying the health check.
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(title="CareerPilot API", lifespan=lifespan)


@app.middleware("http")
async def access_log(request: Request, call_next):
    request_id, start = uuid4().hex[:8], time.perf_counter()
    response = await call_next(request)
    log.info(
        "%s %s %s %d %.0fms",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - start) * 1000,
    )
    response.headers["X-Request-ID"] = request_id
    return response


# Added last so it wraps everything, including error responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(LLMError)
def llm_unavailable(_request: Request, exc: LLMError):
    return JSONResponse({"detail": str(exc)}, status_code=503)


app.include_router(router)
