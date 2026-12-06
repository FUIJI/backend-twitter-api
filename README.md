# backend-twitter-api

[![CI](https://github.com/FUIJI/backend-twitter-api/actions/workflows/ci.yml/badge.svg)](https://github.com/FUIJI/backend-twitter-api/actions/workflows/ci.yml)

A small FastAPI service that returns recent tweets for a hashtag or a user from the X API v2,
in one flat JSON shape. It started as a time-boxed backend take-home exercise and is kept small
on purpose: two endpoints, no database, no SDK.

## API

| Endpoint | Returns |
|---|---|
| `GET /hashtags/{hashtag}?limit=30` | Recent tweets with the hashtag, retweets excluded. `limit` 10–100 |
| `GET /users/{username}?limit=10` | A user's recent tweets, retweets and replies excluded. `limit` 5–100 |
| `GET /health` | `{"status": "ok"}` |

Each tweet:

```json
{
  "account": {"fullname": "Raymond Hettinger", "href": "/raymondh", "id": 42},
  "date": "12:57 PM - 07 Mar 2018",
  "hashtags": ["#python"],
  "likes": 169,
  "replies": 13,
  "retweets": 27,
  "text": "Learning #python"
}
```

| Status | When |
|---|---|
| 200 | Tweets found, or `[]` when there are none |
| 404 | The user does not exist |
| 422 | Invalid hashtag, username or `limit`; X is not called |
| 429 | X's rate limit was hit; `Retry-After` says how long until it resets |
| 502 | X returned an error or could not be reached |

## Design

```text
routes      validate input
  ↓
service     strip # and @, build the response models
  ↓
client      httpx calls to the X API v2, map its payload to ours,
            raise UserNotFoundError / XRateLimited / XAPIError
```

The exception handlers in `app/main.py` are the one place that turns those errors into
404 / 429 / 502, so the client knows nothing about this service's HTTP answers.

- **One HTTP client for the app's lifetime.** It is created and closed in FastAPI's lifespan
  and reaches the routes through `Depends`, so tests swap in a fake without any token.
- **Input is checked before it reaches X.** A hashtag may only hold word characters (any
  script, Thai included), so it cannot change the search query; usernames follow X's rule of
  1–15 letters, digits or underscores.
- **Upstream errors keep their meaning.** An unknown user is a 404 and X's rate limit is a 429
  with `Retry-After`, instead of a generic 500.
- **No SDK.** Two GET endpoints don't need one; `httpx` keeps the calls visible and easy to test.

## Run

```bash
cp .env.example .env        # set TWITTER_BEARER_TOKEN
docker compose up -d --build
```

API docs: http://localhost:8000/docs. The token's X API plan must allow recent search and user
timelines. Without a token the app stops at startup with a clear error.

## Test

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest -q
```

Tests never call X: the client runs against `httpx.MockTransport`, the routes against a fake
service, and one test starts the real lifespan to check the wiring. CI runs the same checks on
pull requests and on pushes to `main`.
