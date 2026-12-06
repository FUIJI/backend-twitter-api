from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_twitter_service
from app.models.models import Tweet
from app.services.twitter_service import TwitterService

router = APIRouter()


@router.get("/{username}", response_model=list[Tweet])
async def get_user_tweets(
    # X usernames: 1-15 letters, digits or underscores.
    username: Annotated[str, Path(pattern=r"^@?[A-Za-z0-9_]{1,15}$", examples=["fastapi"])],
    service: Annotated[TwitterService, Depends(get_twitter_service)],
    limit: Annotated[int, Query(ge=5, le=100, description="Number of tweets (5-100)")] = 10,
):
    """A user's recent tweets (without `@`), retweets and replies excluded."""
    return await service.get_user_tweets(username, limit)
