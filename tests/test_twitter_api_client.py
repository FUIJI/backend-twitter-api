"""The X API client, against httpx.MockTransport: real HTTP handling, no network."""

import time

import httpx
import pytest

from app.services.twitter_api_client import (
    TwitterAPIClient,
    UserNotFoundError,
    XAPIError,
    XRateLimited,
)

SEARCH_PAYLOAD = {
    "data": [
        {
            "id": "1",
            "author_id": "42",
            "text": "Learning #python with #FastAPI",
            "created_at": "2018-03-07T12:57:00.000Z",
            "entities": {"hashtags": [{"tag": "python"}, {"tag": "FastAPI"}]},
            "public_metrics": {"like_count": 169, "reply_count": 13, "retweet_count": 27},
        }
    ],
    "includes": {"users": [{"id": "42", "name": "Raymond Hettinger", "username": "raymondh"}]},
}


def make_client(handler) -> TwitterAPIClient:
    return TwitterAPIClient("test-token", transport=httpx.MockTransport(handler))


async def test_search_sends_the_query_and_maps_the_payload():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=SEARCH_PAYLOAD)

    tweets = await make_client(handler).search_tweets_by_hashtag("python", max_results=30)

    request = seen[0]
    assert request.url.path == "/2/tweets/search/recent"
    assert request.url.params["query"] == "#python -is:retweet"
    assert request.url.params["max_results"] == "30"
    assert request.headers["Authorization"] == "Bearer test-token"
    assert tweets == [
        {
            "account": {"fullname": "Raymond Hettinger", "href": "/raymondh", "id": 42},
            "date": "12:57 PM - 07 Mar 2018",
            "hashtags": ["#python", "#FastAPI"],
            "likes": 169,
            "replies": 13,
            "retweets": 27,
            "text": "Learning #python with #FastAPI",
        }
    ]


async def test_no_results_is_an_empty_list():
    client = make_client(lambda request: httpx.Response(200, json={"meta": {"result_count": 0}}))
    assert await client.search_tweets_by_hashtag("veryrarehashtag123", max_results=10) == []


async def test_user_tweets_looks_up_the_user_then_the_timeline():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/2/users/by/username/raymondh":
            return httpx.Response(200, json={"data": SEARCH_PAYLOAD["includes"]["users"][0]})
        assert request.url.path == "/2/users/42/tweets"
        assert request.url.params["exclude"] == "retweets,replies"
        tweet = {k: v for k, v in SEARCH_PAYLOAD["data"][0].items() if k != "author_id"}
        return httpx.Response(200, json={"data": [tweet]})

    tweets = await make_client(handler).get_user_tweets("raymondh", max_results=5)

    assert [t["account"]["href"] for t in tweets] == ["/raymondh"]
    assert tweets[0]["account"]["id"] == 42


async def test_unknown_user():
    # X answers 200 with an "errors" list for a username that does not exist.
    payload = {"errors": [{"title": "Not Found Error", "detail": "Could not find user"}]}
    client = make_client(lambda request: httpx.Response(200, json=payload))

    with pytest.raises(UserNotFoundError):
        await client.get_user_tweets("nobody_here", max_results=5)


async def test_rate_limit_carries_the_wait_until_reset():
    reset = str(int(time.time()) + 60)
    client = make_client(
        lambda request: httpx.Response(429, headers={"x-rate-limit-reset": reset}, json={})
    )

    with pytest.raises(XRateLimited) as error:
        await client.search_tweets_by_hashtag("python", max_results=10)

    assert 55 <= error.value.retry_after <= 60


def test_rate_limit_without_a_reset_header_has_no_wait():
    response = httpx.Response(429)
    assert TwitterAPIClient._seconds_until_reset(response) is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(401, json={}),
        httpx.Response(403, json={}),
        httpx.Response(500, json={}),
        httpx.Response(503, json={}),
        httpx.Response(200, text="<html>maintenance</html>"),
    ],
)
async def test_other_x_failures_are_api_errors(response):
    client = make_client(lambda request: response)

    with pytest.raises(XAPIError) as error:
        await client.search_tweets_by_hashtag("python", max_results=10)

    assert not isinstance(error.value, XRateLimited)


async def test_network_failure_is_an_api_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    with pytest.raises(XAPIError):
        await make_client(handler).search_tweets_by_hashtag("python", max_results=10)


def test_a_token_is_required():
    with pytest.raises(ValueError):
        TwitterAPIClient("")
