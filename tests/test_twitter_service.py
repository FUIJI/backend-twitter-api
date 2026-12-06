from unittest.mock import AsyncMock

import pytest

from app.models.models import Tweet
from app.services.twitter_service import TwitterService

TWEET = {
    "account": {"fullname": "Raymond Hettinger", "href": "/raymondh", "id": 42},
    "date": "12:57 PM - 07 Mar 2018",
    "hashtags": ["#python"],
    "likes": 169,
    "replies": 13,
    "retweets": 27,
    "text": "Learning #python",
}


@pytest.fixture
def api_client():
    client = AsyncMock()
    client.search_tweets_by_hashtag.return_value = [TWEET]
    client.get_user_tweets.return_value = [TWEET]
    return client


@pytest.mark.parametrize("hashtag", ["python", "#python"])
async def test_hashtag_is_passed_without_the_hash(api_client, hashtag):
    tweets = await TwitterService(api_client).get_tweets_by_hashtag(hashtag, limit=30)

    api_client.search_tweets_by_hashtag.assert_awaited_once_with("python", max_results=30)
    assert tweets == [Tweet(**TWEET)]


@pytest.mark.parametrize("username", ["raymondh", "@raymondh"])
async def test_username_is_passed_without_the_at(api_client, username):
    tweets = await TwitterService(api_client).get_user_tweets(username, limit=5)

    api_client.get_user_tweets.assert_awaited_once_with("raymondh", max_results=5)
    assert tweets == [Tweet(**TWEET)]
