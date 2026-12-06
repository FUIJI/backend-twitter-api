import logging

from app.models.models import Tweet
from app.services.twitter_api_client import TwitterAPIClient

logger = logging.getLogger(__name__)


class TwitterService:
    def __init__(self, api_client: TwitterAPIClient):
        self.api_client = api_client

    async def get_tweets_by_hashtag(self, hashtag: str, limit: int) -> list[Tweet]:
        hashtag = hashtag.lstrip("#")
        tweets_data = await self.api_client.search_tweets_by_hashtag(hashtag, max_results=limit)
        logger.info("Retrieved %d tweets for #%s", len(tweets_data), hashtag)
        return [Tweet(**tweet) for tweet in tweets_data]

    async def get_user_tweets(self, username: str, limit: int) -> list[Tweet]:
        username = username.lstrip("@")
        tweets_data = await self.api_client.get_user_tweets(username, max_results=limit)
        logger.info("Retrieved %d tweets for @%s", len(tweets_data), username)
        return [Tweet(**tweet) for tweet in tweets_data]
