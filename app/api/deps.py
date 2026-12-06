from fastapi import Request

from app.services.twitter_service import TwitterService


def get_twitter_service(request: Request) -> TwitterService:
    """The service built at startup (see `lifespan` in app.main); tests override this."""
    return request.app.state.twitter_service
