import hmac
import logging
from contextlib import asynccontextmanager

from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.api import admin, auth, parent, public, teacher
from app.core.config import get_settings
from app.services.errors import DomainError
from app.telegram.bot import dispatcher, make_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("ptm.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    s.validate_for_startup()
    app.state.bot = None
    if s.telegram_configured:
        app.state.bot = make_bot()
        if s.telegram_webhook_url:
            if len(s.telegram_webhook_secret) < 16:
                raise RuntimeError("TELEGRAM_WEBHOOK_SECRET must be at least 16 characters")
            try:
                await app.state.bot.set_webhook(s.telegram_webhook_url, secret_token=s.telegram_webhook_secret,
                                                allowed_updates=["message", "callback_query"])
                log.info("Telegram webhook registered")
            except Exception as e:
                log.error("Could not register the Telegram webhook: %s", type(e).__name__)
    else:
        log.warning("Telegram is not configured; notifications will stay queued")
    yield
    if app.state.bot:
        await app.state.bot.session.close()


app = FastAPI(title="Parent-Teacher Matching API", lifespan=lifespan,
              docs_url=None if get_settings().is_production else "/api/docs",
              openapi_url=None if get_settings().is_production else "/api/openapi.json")


@app.exception_handler(DomainError)
async def domain_error(_: Request, exc: DomainError):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.middleware("http")
async def security(request: Request, call_next):
    # CSRF defence in depth on top of SameSite=Strict: browsers cannot add this header cross-site.
    if (request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path != "/api/telegram/webhook"
            and request.headers.get("x-requested-with") != "ptm"):
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (auth.router, public.router, parent.router, teacher.router, admin.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/telegram/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    secret = get_settings().telegram_webhook_secret
    if not secret or not hmac.compare_digest((x_telegram_bot_api_secret_token or "").encode(), secret.encode()):
        raise HTTPException(403, "Invalid webhook secret")
    if not request.app.state.bot:
        raise HTTPException(503, "Telegram is not configured")
    bot = request.app.state.bot
    try:
        update = Update.model_validate(await request.json(), context={"bot": bot})
    except ValueError:
        raise HTTPException(422, "Invalid update")
    try:
        await dispatcher().feed_update(bot, update)
    except Exception:
        log.exception("update %s failed", update.update_id)  # answer 200 so Telegram does not loop on it
    return {"ok": True}
