"""HTTP behaviour: validation and error mapping, with a fake service (no lifespan, no token)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.deps import get_twitter_service
from app.main import app
from app.models.models import Tweet
from app.services.twitter_api_client import UserNotFoundError, XAPIError, XRateLimited
from app.services.twitter_service import TwitterService

TWEET = Tweet(
    account={"fullname": "Raymond Hettinger", "href": "/raymondh", "id": 42},
    date="12:57 PM - 07 Mar 2018",
    hashtags=["#python"],
    text="Learning #python",
)


@pytest.fixture
def service():
    fake = AsyncMock()
    fake.get_tweets_by_hashtag.return_value = [TWEET]
    fake.get_user_tweets.return_value = [TWEET]
    app.dependency_overrides[get_twitter_service] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(service):
    # Not used as a context manager, so the lifespan (and its real X client) never starts.
    return TestClient(app)


def test_hashtag_returns_tweets(client, service):
    response = client.get("/hashtags/python", params={"limit": 20})

    assert response.status_code == 200
    assert response.json()[0]["account"]["href"] == "/raymondh"
    service.get_tweets_by_hashtag.assert_awaited_once_with("python", 20)


def test_default_limits(client, service):
    client.get("/hashtags/python")
    client.get("/users/raymondh")

    service.get_tweets_by_hashtag.assert_awaited_once_with("python", 30)
    service.get_user_tweets.assert_awaited_once_with("raymondh", 10)


@pytest.mark.parametrize(
    "path",
    [
        "/hashtags/สงกรานต์",  # Thai vowel and tone marks must count as word characters
        "/hashtags/%23python",  # a leading #, URL-encoded
        "/users/@raymondh",
    ],
)
def test_accepted_input(client, path):
    assert client.get(path).status_code == 200


def test_no_tweets_is_an_empty_list(client, service):
    service.get_tweets_by_hashtag.return_value = []

    response = client.get("/hashtags/veryrarehashtag123")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "path",
    [
        "/hashtags/python OR from:someone",  # would change the search query
        "/hashtags/py-thon",
        "/hashtags/%23%23python",
        "/hashtags/python?limit=5",  # X search needs at least 10
        "/hashtags/python?limit=101",
        "/users/not a user",
        "/users/name_longer_than_15",
        "/users/raymondh?limit=4",
    ],
)
def test_invalid_input_is_rejected_before_calling_x(client, service, path):
    assert client.get(path).status_code == 422
    service.get_tweets_by_hashtag.assert_not_awaited()
    service.get_user_tweets.assert_not_awaited()


def test_unknown_user_is_404(client, service):
    service.get_user_tweets.side_effect = UserNotFoundError("nobody_here")

    response = client.get("/users/nobody_here")

    assert response.status_code == 404
    assert response.json() == {"detail": "User @nobody_here not found"}


def test_rate_limit_is_429_with_retry_after(client, service):
    service.get_tweets_by_hashtag.side_effect = XRateLimited(retry_after=42)

    response = client.get("/hashtags/python")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "42"


def test_x_failure_is_502(client, service):
    service.get_user_tweets.side_effect = XAPIError("X API returned 503")

    response = client.get("/users/raymondh")

    assert response.status_code == 502
    assert response.json() == {"detail": "X API returned 503"}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_lifespan_wires_the_service_and_closes_its_client(monkeypatch):
    monkeypatch.setattr(main.settings, "TWITTER_BEARER_TOKEN", "test-token")

    with TestClient(app):
        service = get_twitter_service(SimpleNamespace(app=app))
        assert isinstance(service, TwitterService)
        assert not service.api_client.client.is_closed

    assert service.api_client.client.is_closed


def test_startup_fails_without_a_token(monkeypatch):
    monkeypatch.setattr(main.settings, "TWITTER_BEARER_TOKEN", "")

    with pytest.raises(ValueError, match="TWITTER_BEARER_TOKEN"), TestClient(app):
        pass
