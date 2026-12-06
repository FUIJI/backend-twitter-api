import logging
import time
from datetime import datetime
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class XAPIError(Exception):
    """The X API returned an error or could not be reached."""


class XRateLimited(XAPIError):
    def __init__(self, retry_after: int | None):
        super().__init__("X API rate limit reached")
        self.retry_after = retry_after


class UserNotFoundError(Exception):
    def __init__(self, username: str):
        super().__init__(f"User @{username} not found")
        self.username = username


class TwitterAPIClient:
    """Calls the X API v2 over plain HTTP and maps its payload to this service's shape."""

    def __init__(
        self,
        bearer_token: str,
        base_url: str = "https://api.x.com/2",
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not bearer_token:
            raise ValueError("TWITTER_BEARER_TOKEN is not set")

        self.client = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {bearer_token}"},
            timeout=timeout,
            transport=transport,
        )

    async def search_tweets_by_hashtag(
        self, hashtag: str, max_results: int
    ) -> list[dict[str, Any]]:
        """Recent tweets with the hashtag, retweets excluded. X accepts 10-100 results."""
        params = {
            "query": f"#{hashtag} -is:retweet",
            "max_results": max_results,
            "tweet.fields": "created_at,public_metrics,entities,author_id,text",
            "expansions": "author_id",
            "user.fields": "name,username,id",
        }
        data = await self._get("/tweets/search/recent", params)
        return self._transform_response(data)

    async def get_user_tweets(self, username: str, max_results: int) -> list[dict[str, Any]]:
        """A user's recent tweets, without retweets or replies. X accepts 5-100 results."""
        user_data = await self._get(
            f"/users/by/username/{username}", {"user.fields": "id,name,username"}
        )
        # X answers 200 with an "errors" list, and no "data", for an unknown user.
        if "data" not in user_data:
            raise UserNotFoundError(username)
        user = user_data["data"]

        params = {
            "max_results": max_results,
            "tweet.fields": "created_at,public_metrics,entities,text",
            "exclude": "retweets,replies",
        }
        tweets_data = await self._get(f"/users/{user['id']}/tweets", params)

        for tweet in tweets_data.get("data", []):
            tweet["author_id"] = user["id"]
        tweets_data.setdefault("includes", {})["users"] = [user]
        return self._transform_response(tweets_data)

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self.client.get(path, params=params)
        except httpx.HTTPError as e:
            logger.warning("X API unreachable on %s: %r", path, e)
            raise XAPIError("X API could not be reached") from e

        if response.status_code == 429:
            raise XRateLimited(self._seconds_until_reset(response))
        if response.is_error:
            logger.warning("X API %s on %s: %s", response.status_code, path, response.text[:300])
            raise XAPIError(f"X API returned {response.status_code}")
        try:
            return response.json()
        except ValueError as e:
            raise XAPIError("X API returned a response that is not JSON") from e

    @staticmethod
    def _seconds_until_reset(response: httpx.Response) -> int | None:
        reset = response.headers.get("x-rate-limit-reset", "")
        return max(int(reset) - int(time.time()), 0) if reset.isdigit() else None

    def _transform_response(self, api_response: dict[str, Any]) -> list[dict[str, Any]]:
        users = {user["id"]: user for user in api_response.get("includes", {}).get("users", [])}

        tweets = []
        for tweet in api_response.get("data", []):
            author = users.get(tweet.get("author_id"), {})
            metrics = tweet.get("public_metrics", {})
            hashtags = tweet.get("entities", {}).get("hashtags", [])
            tweets.append(
                {
                    "account": {
                        "fullname": author.get("name", "Unknown"),
                        "href": f"/{author.get('username', '')}",
                        "id": int(author.get("id", 0)),
                    },
                    "date": self._format_date(tweet.get("created_at", "")),
                    "hashtags": [f"#{tag['tag']}" for tag in hashtags],
                    "likes": metrics.get("like_count", 0),
                    "replies": metrics.get("reply_count", 0),
                    "retweets": metrics.get("retweet_count", 0),
                    "text": tweet.get("text", ""),
                }
            )
        return tweets

    @staticmethod
    def _format_date(iso_date: str) -> str:
        """`2018-03-07T12:57:00.000Z` -> `12:57 PM - 07 Mar 2018`."""
        try:
            dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        except ValueError:
            return iso_date
        return dt.strftime("%I:%M %p - %d %b %Y")

    async def close(self) -> None:
        await self.client.aclose()
