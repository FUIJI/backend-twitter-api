from pydantic import BaseModel


class Account(BaseModel):
    fullname: str
    href: str
    id: int


class Tweet(BaseModel):
    account: Account
    date: str
    hashtags: list[str] = []
    likes: int = 0
    replies: int = 0
    retweets: int = 0
    text: str
