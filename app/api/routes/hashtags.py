from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_twitter_service
from app.models.models import Tweet
from app.services.twitter_service import TwitterService

router = APIRouter()


@router.get("/{hashtag}", response_model=list[Tweet])
async def get_tweets_by_hashtag(
    # Word characters only (any script), so the value cannot change the search query.
    hashtag: Annotated[str, Path(pattern=r"^#?\w{1,100}$", examples=["python"])],
    service: Annotated[TwitterService, Depends(get_twitter_service)],
    limit: Annotated[int, Query(ge=10, le=100, description="Number of tweets (10-100)")] = 30,
):
    """Recent tweets with the hashtag (without `#`), retweets excluded."""
    return await service.get_tweets_by_hashtag(hashtag, limit)
