import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .routers import (
    auth,
    checkouts,
    health,
    images,
    intake,
    items,
    locations,
    settings as settings_router,
    system,
)

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="InventorySite",
    docs_url="/api/docs" if settings.debug else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.debug else None,
)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-requested-with"


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    """Require a custom header on state-changing API calls.

    Browsers can't add custom headers to cross-site requests without a CORS
    preflight, and this API sends no CORS headers, so a forged form post or
    cross-origin fetch from another site is rejected. Works alongside the
    SameSite=Lax session cookie.
    """
    if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
        if request.headers.get(CSRF_HEADER) != "inventory":
            return JSONResponse({"detail": "Missing CSRF header"}, status_code=403)
    return await call_next(request)


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(checkouts.router)
app.include_router(images.router)
app.include_router(intake.router)
app.include_router(locations.router)
app.include_router(system.router)
app.include_router(settings_router.router)
