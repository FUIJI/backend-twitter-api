import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import hashtags, users
from app.core.config import settings
from app.services.twitter_api_client import (
    TwitterAPIClient,
    UserNotFoundError,
    XAPIError,
    XRateLimited,
)
from app.services.twitter_service import TwitterService

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One HTTP client for the app's lifetime; fails fast at startup without a token.
    client = TwitterAPIClient(
        bearer_token=settings.TWITTER_BEARER_TOKEN,
        base_url=settings.X_API_BASE_URL,
        timeout=settings.X_API_TIMEOUT,
    )
    app.state.twitter_service = TwitterService(client)
    yield
    await client.close()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Recent tweets by hashtag or by user, from the X API v2.",
    lifespan=lifespan,
)

app.include_router(hashtags.router, prefix="/hashtags", tags=["Hashtags"])
app.include_router(users.router, prefix="/users", tags=["Users"])


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}


# Errors from the layers below become HTTP answers here, and only here.
@app.exception_handler(UserNotFoundError)
async def user_not_found(request: Request, exc: UserNotFoundError):
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(XRateLimited)
async def x_rate_limited(request: Request, exc: XRateLimited):
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
    return JSONResponse({"detail": str(exc)}, status_code=429, headers=headers)


@app.exception_handler(XAPIError)
async def x_api_error(request: Request, exc: XAPIError):
    return JSONResponse({"detail": str(exc)}, status_code=502)
